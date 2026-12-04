import { app, type BrowserWindow, dialog, ipcMain, type IpcMainInvokeEvent, session } from 'electron'
import * as crypto from 'node:crypto'
import * as fs from 'node:fs'
import * as path from 'node:path'
import { z } from 'zod'
import {
  type DesktopActiveEnvironment,
  type DesktopAppPaths,
  type DesktopPreferences,
  loadDesktopPreferences,
  resolveEnvironmentSubpaths,
  saveDesktopPreferences,
  writeActiveEnvironment,
} from './app-paths'
import { type BackendManager, type BackendStatusSnapshot } from './backend-manager'
import { listWindowsPrinters, printIsolatedPayload, saveIsolatedPdf } from './printer-manager'

export const ALLOWED_IPC_CHANNELS = [
  'desktop:getRuntimeInfo',
  'desktop:restartBackend',
  'desktop:switchEnvironment',
  'desktop:reloadWindow',
  'desktop:selectBackupDirectory',
  'desktop:selectAndVerifyBackupFile',
  'desktop:restoreBackupExclusive',
  'desktop:listPrinters',
  'desktop:updatePrinterPreferences',
  'desktop:printDocument',
  'desktop:saveDocumentPdf',
] as const

export type AllowedIpcChannel = (typeof ALLOWED_IPC_CHANNELS)[number]

const PrinterPrefsUpdateSchema = z.object({
  defaultReceiptPrinter: z.string().max(200).nullable().optional(),
  defaultBarcodePrinter: z.string().max(200).nullable().optional(),
})

const SavePdfArgsSchema = z.object({
  payload: z.unknown(),
  filename: z.string().min(1).max(120),
})

const PrintDocArgsSchema = z.object({
  payload: z.unknown(),
  options: z.unknown().optional(),
})

const SwitchEnvSchema = z.object({
  environment: z.enum(['production', 'demo']),
})

const RestoreBackupSchema = z.object({
  source: z.enum(['internal', 'external']),
  filename: z.string().min(1).max(180).optional(),
  candidateToken: z.string().min(8).max(128).optional(),
  confirmPhrase: z.literal('RESTORE'),
  allowDifferentInstance: z.boolean().optional(),
})

export function isTrustedSenderUrl(frameUrl: string | undefined, expectedUiOrigin: string): boolean {
  if (!frameUrl) return false
  try {
    const parsed = new URL(frameUrl)
    return parsed.origin === expectedUiOrigin
  } catch {
    return false
  }
}

export function assertTrustedIpcSender(event: IpcMainInvokeEvent, expectedUiOrigin: string): void {
  const frameUrl = event.senderFrame?.url
  if (!isTrustedSenderUrl(frameUrl, expectedUiOrigin)) {
    throw new Error('Blocked IPC call from untrusted sender frame.')
  }
}

export interface DesktopRuntimeInfo {
  isDesktop: true
  appName: string
  appVersion: string
  isPackaged: boolean
  platform: NodeJS.Platform
  arch: string
  activeEnvironment: DesktopActiveEnvironment
  apiOrigin: string | null
  backendStatus: BackendStatusSnapshot
  dataDirectories: {
    bucket: DesktopAppPaths['bucket']
    root: string
    data: string
    logs: string
    backups: string
    exports: string
  }
  preferences: Pick<
    DesktopPreferences,
    'defaultReceiptPrinter' | 'defaultBarcodePrinter' | 'silentPrintEnabled'
  >
}

interface PendingExternalBackupCandidate {
  token: string
  filePath: string
  activeEnvironment: DesktopActiveEnvironment
}

export function registerDesktopIpcHandlers(deps: {
  getMainWindow: () => BrowserWindow | null
  expectedUiOrigin: string
  backendManager: BackendManager
  appPaths: DesktopAppPaths
}): void {
  const { getMainWindow, expectedUiOrigin, backendManager, appPaths } = deps
  let pendingExternalBackup: PendingExternalBackupCandidate | null = null

  for (const channel of ALLOWED_IPC_CHANNELS) {
    ipcMain.removeHandler(channel)
  }

  ipcMain.handle('desktop:getRuntimeInfo', (event): DesktopRuntimeInfo => {
    assertTrustedIpcSender(event, expectedUiOrigin)
    const prefs = loadDesktopPreferences(appPaths.config)
    const activeEnv = backendManager.getActiveEnvironment()
    const envDirs = resolveEnvironmentSubpaths(appPaths, activeEnv)
    return {
      isDesktop: true,
      appName: 'SmartRetail',
      appVersion: app.getVersion(),
      isPackaged: app.isPackaged,
      platform: process.platform,
      arch: process.arch,
      activeEnvironment: activeEnv,
      apiOrigin: backendManager.getApiOrigin(),
      backendStatus: backendManager.getStatusSnapshot(),
      dataDirectories: {
        bucket: appPaths.bucket,
        root: appPaths.root,
        data: envDirs.data,
        logs: envDirs.logs,
        backups: envDirs.backups,
        exports: envDirs.exports,
      },
      preferences: {
        defaultReceiptPrinter: prefs.defaultReceiptPrinter,
        defaultBarcodePrinter: prefs.defaultBarcodePrinter,
        silentPrintEnabled: prefs.silentPrintEnabled,
      },
    }
  })

  ipcMain.handle('desktop:restartBackend', async (event) => {
    assertTrustedIpcSender(event, expectedUiOrigin)
    return backendManager.start()
  })

  ipcMain.handle('desktop:switchEnvironment', async (event, rawArgs: unknown) => {
    assertTrustedIpcSender(event, expectedUiOrigin)
    const args = SwitchEnvSchema.parse(rawArgs)
    pendingExternalBackup = null

    await backendManager.stop()
    try {
      const desktopSession = session.fromPartition('persist:smartretail-desktop')
      await desktopSession.clearStorageData({ storages: ['cookies'] })
    } catch {
      // ignore session cleanup error if running without default session
    }

    writeActiveEnvironment(appPaths.config, args.environment)
    backendManager.setActiveEnvironment(args.environment)
    return backendManager.start()
  })

  ipcMain.handle('desktop:reloadWindow', async (event) => {
    assertTrustedIpcSender(event, expectedUiOrigin)
    const win = getMainWindow()
    if (!win || win.isDestroyed()) {
      return false
    }
    await win.loadURL(expectedUiOrigin)
    return true
  })

  ipcMain.handle('desktop:selectBackupDirectory', async (event) => {
    assertTrustedIpcSender(event, expectedUiOrigin)
    const win = getMainWindow()
    const result = win
      ? await dialog.showOpenDialog(win, {
          title: 'Select Additional Backup Folder',
          properties: ['openDirectory', 'createDirectory'],
        })
      : await dialog.showOpenDialog({
          title: 'Select Additional Backup Folder',
          properties: ['openDirectory', 'createDirectory'],
        })

    if (result.canceled || result.filePaths.length === 0) {
      return { canceled: true, path: null }
    }
    return { canceled: false, path: result.filePaths[0] }
  })

  ipcMain.handle('desktop:selectAndVerifyBackupFile', async (event) => {
    assertTrustedIpcSender(event, expectedUiOrigin)
    const win = getMainWindow()
    const activeEnv = backendManager.getActiveEnvironment()
    const envDirs = resolveEnvironmentSubpaths(appPaths, activeEnv)
    const dialogOpts = {
      title: 'Select SmartRetail Backup File to Verify',
      defaultPath: envDirs.backups,
      filters: [
        { name: 'SQLite Database Backups', extensions: ['db', 'sqlite', 'sqlite3'] },
      ],
      properties: ['openFile'] as ('openFile')[],
    }
    const result = win
      ? await dialog.showOpenDialog(win, dialogOpts)
      : await dialog.showOpenDialog(dialogOpts)

    if (result.canceled || result.filePaths.length === 0) {
      return { canceled: true, candidateToken: null, filename: null, verification: null }
    }

    const selectedPath = path.resolve(result.filePaths[0])
    const cli = await backendManager.runMaintenanceCli(['--verify-backup', selectedPath])
    let verification: Record<string, unknown> | null = null
    try {
      verification = JSON.parse(cli.stdout) as Record<string, unknown>
    } catch {
      verification = {
        valid: false,
        errors: [cli.stderr || 'Failed to parse backup verification output.'],
      }
    }

    const isValid = Boolean(verification && verification.valid === true)
    let candidateToken: string | null = null
    if (isValid) {
      candidateToken = crypto.randomBytes(16).toString('hex')
      pendingExternalBackup = {
        token: candidateToken,
        filePath: selectedPath,
        activeEnvironment: activeEnv,
      }
    } else {
      pendingExternalBackup = null
    }

    return {
      canceled: false,
      candidateToken,
      filename: path.basename(selectedPath),
      verification,
    }
  })

  ipcMain.handle('desktop:restoreBackupExclusive', async (event, rawArgs: unknown) => {
    assertTrustedIpcSender(event, expectedUiOrigin)
    const args = RestoreBackupSchema.parse(rawArgs)
    const activeEnv = backendManager.getActiveEnvironment()
    const envDirs = resolveEnvironmentSubpaths(appPaths, activeEnv)

    let targetPath: string
    if (args.source === 'internal') {
      const safeName = (args.filename || '').trim()
      if (!/^[A-Za-z0-9._-]+\.(db|sqlite|sqlite3)$/i.test(safeName)) {
        return {
          ok: false,
          error: 'Invalid backup filename.',
          backendStatus: backendManager.getStatusSnapshot(),
        }
      }
      targetPath = path.resolve(envDirs.backups, safeName)
      const rel = path.relative(path.resolve(envDirs.backups), targetPath)
      if (rel.startsWith('..') || path.isAbsolute(rel) || !fs.existsSync(targetPath)) {
        return {
          ok: false,
          error: 'Backup snapshot file was not found in local backups folder.',
          backendStatus: backendManager.getStatusSnapshot(),
        }
      }
    } else {
      if (
        !pendingExternalBackup ||
        !args.candidateToken ||
        pendingExternalBackup.token !== args.candidateToken ||
        pendingExternalBackup.activeEnvironment !== activeEnv ||
        !fs.existsSync(pendingExternalBackup.filePath)
      ) {
        return {
          ok: false,
          error: 'Please select and verify the external backup file again before restoring.',
          backendStatus: backendManager.getStatusSnapshot(),
        }
      }
      targetPath = pendingExternalBackup.filePath
      pendingExternalBackup = null
    }

    await backendManager.stop()
    try {
      const desktopSession = session.fromPartition('persist:smartretail-desktop')
      await desktopSession.clearStorageData({ storages: ['cookies'] })
    } catch {
      // ignore if session unavailable
    }

    let restoreResult: { ok: boolean; exitCode: number | null; stdout: string; stderr: string }
    try {
      const cliArgs = ['--restore-file', targetPath]
      if (args.allowDifferentInstance) {
        cliArgs.push('--allow-different-instance')
      }
      restoreResult = await backendManager.runMaintenanceCli(cliArgs)
    } finally {
      await backendManager.start()
    }

    let parsedOut: Record<string, unknown> | null = null
    try {
      parsedOut = JSON.parse(restoreResult.stdout) as Record<string, unknown>
    } catch {
      parsedOut = null
    }
    let parsedErr: Record<string, unknown> | null = null
    try {
      parsedErr = JSON.parse(restoreResult.stderr) as Record<string, unknown>
    } catch {
      parsedErr = null
    }

    return {
      ok: restoreResult.ok && (parsedOut === null || parsedOut.restored !== false),
      details: parsedOut,
      error: restoreResult.ok
        ? null
        : (parsedErr?.detail as string) ||
          (parsedOut?.error as string) ||
          restoreResult.stderr ||
          'Exclusive backup restore failed.',
      backendStatus: backendManager.getStatusSnapshot(),
    }
  })

  ipcMain.handle('desktop:listPrinters', async (event) => {
    assertTrustedIpcSender(event, expectedUiOrigin)
    const win = getMainWindow()
    if (!win || win.isDestroyed()) return []
    return listWindowsPrinters(win)
  })

  ipcMain.handle('desktop:updatePrinterPreferences', (event, rawInput: unknown) => {
    assertTrustedIpcSender(event, expectedUiOrigin)
    const parsed = PrinterPrefsUpdateSchema.parse(rawInput)
    const existing = loadDesktopPreferences(appPaths.config)
    const updated: DesktopPreferences = {
      ...existing,
      defaultReceiptPrinter:
        parsed.defaultReceiptPrinter !== undefined
          ? parsed.defaultReceiptPrinter
          : existing.defaultReceiptPrinter,
      defaultBarcodePrinter:
        parsed.defaultBarcodePrinter !== undefined
          ? parsed.defaultBarcodePrinter
          : existing.defaultBarcodePrinter,
      silentPrintEnabled: false,
    }
    saveDesktopPreferences(appPaths.config, updated)
    return {
      defaultReceiptPrinter: updated.defaultReceiptPrinter,
      defaultBarcodePrinter: updated.defaultBarcodePrinter,
      silentPrintEnabled: updated.silentPrintEnabled,
    }
  })

  ipcMain.handle('desktop:printDocument', async (event, rawArgs: unknown) => {
    assertTrustedIpcSender(event, expectedUiOrigin)
    const win = getMainWindow()
    if (!win || win.isDestroyed()) {
      return { status: 'failed' as const, message: 'Desktop window unavailable.' }
    }
    const args = PrintDocArgsSchema.parse(rawArgs)
    return printIsolatedPayload(win, args.payload, args.options)
  })

  ipcMain.handle('desktop:saveDocumentPdf', async (event, rawArgs: unknown) => {
    assertTrustedIpcSender(event, expectedUiOrigin)
    const win = getMainWindow()
    if (!win || win.isDestroyed()) {
      return { status: 'failed' as const, message: 'Desktop window unavailable.' }
    }
    const args = SavePdfArgsSchema.parse(rawArgs)
    return saveIsolatedPdf(win, args.payload, args.filename, appPaths.exports)
  })
}

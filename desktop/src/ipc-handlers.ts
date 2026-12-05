import { app, type BrowserWindow, clipboard, dialog, ipcMain, type IpcMainInvokeEvent, session } from 'electron'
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
import { DESKTOP_SESSION_COOKIE, type BackendManager, type BackendStatusSnapshot } from './backend-manager'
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
  'desktop:copyText',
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

const CopyTextArgsSchema = z.object({
  text: z.string().min(1).max(256),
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
  recoveryCredentials: z.object({ email: z.string().min(1).max(254), password: z.string().min(1).max(200) }).optional(),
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
  launchToken: string
  sha256: string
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
    return backendManager.runExclusiveLifecycle(() => backendManager.start())
  })

  ipcMain.handle('desktop:switchEnvironment', async (event, rawArgs: unknown) => {
    assertTrustedIpcSender(event, expectedUiOrigin)
    const args = SwitchEnvSchema.parse(rawArgs)
    return backendManager.runExclusiveLifecycle(async () => {
      pendingExternalBackup = null
      await backendManager.stop()
      const desktopSession = session.fromPartition('persist:smartretail-desktop')
      await desktopSession.clearStorageData({ storages: ['cookies'] })
      writeActiveEnvironment(appPaths.config, args.environment)
      backendManager.setActiveEnvironment(args.environment)
      return backendManager.start()
    })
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
    const launchToken = backendManager.getLaunchToken()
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

    const selectedPath = fs.realpathSync(result.filePaths[0])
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

    const sha256 = verification?.sha256
    let candidateToken: string | null = null
    if (verification?.valid === true && typeof sha256 === 'string' && /^[0-9a-f]{64}$/.test(sha256)
        && launchToken === backendManager.getLaunchToken()) {
      candidateToken = crypto.randomBytes(16).toString('hex')
      pendingExternalBackup = {
        token: candidateToken,
        filePath: selectedPath,
        activeEnvironment: activeEnv,
        launchToken,
        sha256,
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
    const win = getMainWindow()
    if (!win || win.isDestroyed() || event.sender !== win.webContents || event.senderFrame?.parent) {
      throw new Error('Restore is available from the main SmartRetail window.')
    }
    const args = RestoreBackupSchema.parse(rawArgs)
    try {
      return await backendManager.runExclusiveLifecycle(async () => {
        const activeEnv = backendManager.getActiveEnvironment()
        const envDirs = resolveEnvironmentSubpaths(appPaths, activeEnv)
        let targetPath: string
        let digest: string | undefined
        if (args.source === 'internal') {
          const name = args.filename?.trim() ?? ''
          if (!/^[A-Za-z0-9._-]+\.db$/i.test(name)) throw new Error('Invalid managed backup filename.')
          targetPath = fs.realpathSync(path.join(envDirs.backups, name))
          if (path.dirname(targetPath) !== fs.realpathSync(envDirs.backups)) {
            throw new Error('Select a backup in the current workspace.')
          }
        } else {
          const candidate = pendingExternalBackup
          if (
            !candidate || args.candidateToken !== candidate.token ||
            candidate.activeEnvironment !== activeEnv || candidate.launchToken !== backendManager.getLaunchToken()
          ) {
            throw new Error('Select and verify the external backup again before restoring.')
          }
          targetPath = candidate.filePath
          digest = candidate.sha256
        }

        const desktopSession = session.fromPartition('persist:smartretail-desktop')
        const origin = backendManager.getApiOrigin()
        const cookies = origin ? await desktopSession.cookies.get({ url: origin, name: DESKTOP_SESSION_COOKIE }) : []
        const grant = await backendManager.authorizeNativeRestore(
          {
            backupPath: targetPath, backupSha256: digest, confirmationText: args.confirmPhrase,
            confirmMigration: args.allowDifferentInstance ?? false,
            recoveryCredentials: args.recoveryCredentials,
          },
          cookies.find((cookie) => cookie.httpOnly)?.value,
        )
        pendingExternalBackup = null

        // A timed-out shutdown leaves the backend running and never starts the restore process.
        await backendManager.stop({ graceful: true })
        let result: Awaited<ReturnType<BackendManager['runMaintenanceCli']>>
        try {
          result = await backendManager.runMaintenanceCli(['--restore-file', targetPath], grant)
          if (result.ok) await desktopSession.clearStorageData({ storages: ['cookies'] })
        } finally {
          await backendManager.start()
        }

        const backendStatus = backendManager.getStatusSnapshot()
        let details: Record<string, unknown> | null = null
        if (result.ok) {
          details = JSON.parse(result.stdout) as Record<string, unknown>
          if (details.restored === true && backendStatus.phase === 'ready' && backendStatus.databaseStatus === 'connected') {
            return { ok: true, details, error: null, backendStatus }
          }
          return { ok: false, details, error: 'Check the ledger recovery screen after restarting SmartRetail.', backendStatus }
        }
        const failure = result.stderr.startsWith('{') ? JSON.parse(result.stderr) as { detail?: string } : null
        return { ok: false, error: failure?.detail || 'Exclusive backup restore failed.', backendStatus }
      })
    } catch (error) {
      return {
        ok: false,
        error: error instanceof Error ? error.message : 'Exclusive backup restore failed.',
        backendStatus: backendManager.getStatusSnapshot(),
      }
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

  ipcMain.handle('desktop:copyText', async (event, rawArgs: unknown) => {
    assertTrustedIpcSender(event, expectedUiOrigin)
    const parsed = CopyTextArgsSchema.parse(rawArgs)
    try {
      await clipboard.writeText(parsed.text)
      return { ok: (await clipboard.readText()) === parsed.text }
    } catch {
      return { ok: false }
    }
  })
}

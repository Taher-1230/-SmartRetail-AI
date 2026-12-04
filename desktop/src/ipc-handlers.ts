import { app, type BrowserWindow, ipcMain, type IpcMainInvokeEvent } from 'electron'
import { z } from 'zod'
import {
  type DesktopAppPaths,
  type DesktopPreferences,
  loadDesktopPreferences,
  saveDesktopPreferences,
} from './app-paths'
import { type BackendManager, type BackendStatusSnapshot } from './backend-manager'
import { listWindowsPrinters, printIsolatedPayload, saveIsolatedPdf } from './printer-manager'

export const ALLOWED_IPC_CHANNELS = [
  'desktop:getRuntimeInfo',
  'desktop:restartBackend',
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

export function registerDesktopIpcHandlers(deps: {
  getMainWindow: () => BrowserWindow | null
  expectedUiOrigin: string
  backendManager: BackendManager
  appPaths: DesktopAppPaths
}): void {
  const { getMainWindow, expectedUiOrigin, backendManager, appPaths } = deps

  for (const channel of ALLOWED_IPC_CHANNELS) {
    ipcMain.removeHandler(channel)
  }

  ipcMain.handle('desktop:getRuntimeInfo', (event): DesktopRuntimeInfo => {
    assertTrustedIpcSender(event, expectedUiOrigin)
    const prefs = loadDesktopPreferences(appPaths.config)
    return {
      isDesktop: true,
      appName: 'SmartRetail',
      appVersion: app.getVersion(),
      isPackaged: app.isPackaged,
      platform: process.platform,
      arch: process.arch,
      apiOrigin: backendManager.getApiOrigin(),
      backendStatus: backendManager.getStatusSnapshot(),
      dataDirectories: {
        bucket: appPaths.bucket,
        root: appPaths.root,
        data: appPaths.data,
        logs: appPaths.logs,
        backups: appPaths.backups,
        exports: appPaths.exports,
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

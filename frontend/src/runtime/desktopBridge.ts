export interface DesktopPrinterInfo {
  name: string
  displayName: string
  description: string
  isDefault: boolean
  status: number
}

export interface DesktopBackendStatus {
  phase: 'idle' | 'starting' | 'ready' | 'unconfigured' | 'crashed' | 'error' | 'stopped'
  databaseStatus: 'unknown' | 'connected' | 'unconfigured' | 'unreachable'
  port: number | null
  apiOrigin: string | null
  errorMessage: string | null
  logs: string[]
}

export interface DesktopRuntimeInfo {
  isDesktop: true
  appName: string
  appVersion: string
  isPackaged: boolean
  platform: string
  arch: string
  apiOrigin: string | null
  backendStatus: DesktopBackendStatus
  dataDirectories: {
    bucket: 'dev' | 'test' | 'app'
    root: string
    data: string
    logs: string
    backups: string
    exports: string
  }
  preferences: {
    defaultReceiptPrinter: string | null
    defaultBarcodePrinter: string | null
    silentPrintEnabled: boolean
  }
}

export interface DesktopPrintResult {
  status: 'submitted' | 'cancelled' | 'failed'
  message: string
  deviceName?: string
}

export interface DesktopSavePdfResult {
  status: 'saved' | 'cancelled' | 'failed'
  filePath?: string
  message: string
}

interface RawDesktopBridge {
  isDesktop?: boolean
  getRuntimeInfo?: () => Promise<DesktopRuntimeInfo>
  restartBackend?: () => Promise<DesktopBackendStatus>
  listPrinters?: () => Promise<DesktopPrinterInfo[]>
  updatePrinterPreferences?: (prefs: {
    defaultReceiptPrinter?: string | null
    defaultBarcodePrinter?: string | null
  }) => Promise<DesktopRuntimeInfo['preferences']>
  printDocument?: (
    payload: unknown,
    options?: { deviceName?: string | null; copies?: number; silent?: boolean },
  ) => Promise<DesktopPrintResult>
  saveDocumentPdf?: (payload: unknown, filename: string) => Promise<DesktopSavePdfResult>
  onBackendStatus?: (callback: (status: DesktopBackendStatus) => void) => () => void
}

declare global {
  interface Window {
    smartretailDesktop?: RawDesktopBridge
  }
}

export function isDesktopRuntime(): boolean {
  return typeof window !== 'undefined' && Boolean(window.smartretailDesktop?.isDesktop)
}

export const desktopBridge = {
  isDesktop(): boolean {
    return isDesktopRuntime()
  },

  async getRuntimeInfo(): Promise<DesktopRuntimeInfo | null> {
    if (!window.smartretailDesktop?.getRuntimeInfo) return null
    return window.smartretailDesktop.getRuntimeInfo()
  },

  async restartBackend(): Promise<DesktopBackendStatus | null> {
    if (!window.smartretailDesktop?.restartBackend) return null
    return window.smartretailDesktop.restartBackend()
  },

  async listPrinters(): Promise<DesktopPrinterInfo[]> {
    if (!window.smartretailDesktop?.listPrinters) return []
    return window.smartretailDesktop.listPrinters()
  },

  async updatePrinterPreferences(prefs: {
    defaultReceiptPrinter?: string | null
    defaultBarcodePrinter?: string | null
  }): Promise<DesktopRuntimeInfo['preferences'] | null> {
    if (!window.smartretailDesktop?.updatePrinterPreferences) return null
    return window.smartretailDesktop.updatePrinterPreferences(prefs)
  },

  async printDocument(
    payload: unknown,
    options?: { deviceName?: string | null; copies?: number; silent?: boolean },
  ): Promise<DesktopPrintResult | null> {
    if (!window.smartretailDesktop?.printDocument) return null
    return window.smartretailDesktop.printDocument(payload, options)
  },

  async saveDocumentPdf(payload: unknown, filename: string): Promise<DesktopSavePdfResult | null> {
    if (!window.smartretailDesktop?.saveDocumentPdf) return null
    return window.smartretailDesktop.saveDocumentPdf(payload, filename)
  },

  subscribeBackendStatus(callback: (status: DesktopBackendStatus) => void): () => void {
    if (!window.smartretailDesktop?.onBackendStatus) return () => {}
    return window.smartretailDesktop.onBackendStatus(callback)
  },
}

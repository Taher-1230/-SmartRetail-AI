export interface DesktopPrinterInfo {
  name: string
  displayName: string
  description: string
  isDefault?: boolean
  status?: number
}

export type DesktopActiveEnvironment = 'production' | 'demo'

export interface DesktopBackendStatus {
  phase: 'idle' | 'starting' | 'ready' | 'unconfigured' | 'crashed' | 'error' | 'stopped'
  databaseStatus:
    | 'unknown'
    | 'connected'
    | 'needs_setup'
    | 'recovery_required'
    | 'unconfigured'
    | 'unreachable'
  activeEnvironment?: DesktopActiveEnvironment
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
  activeEnvironment?: DesktopActiveEnvironment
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

export interface DesktopExternalBackupPickResult {
  canceled: boolean
  candidateToken: string | null
  filename: string | null
  verification: {
    valid: boolean
    environment?: string | null
    schemaVersion?: string | null
    dbInstanceId?: string | null
    sameDatabaseInstance?: boolean
    sha256?: string
    recordCounts?: Record<string, number>
    errors?: string[]
  } | null
}

export interface DesktopExclusiveRestoreResult {
  ok: boolean
  details?: Record<string, unknown> | null
  error?: string | null
  backendStatus: DesktopBackendStatus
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
  switchEnvironment?: (environment: DesktopActiveEnvironment) => Promise<DesktopBackendStatus>
  reloadWindow?: () => Promise<boolean>
  selectBackupDirectory?: () => Promise<{ canceled: boolean; path: string | null }>
  selectAndVerifyBackupFile?: () => Promise<DesktopExternalBackupPickResult>
  restoreBackupExclusive?: (payload: {
    source: 'internal' | 'external'
    filename?: string
    candidateToken?: string
    confirmPhrase: 'RESTORE'
    allowDifferentInstance?: boolean
    recoveryCredentials?: { email: string; password: string }
  }) => Promise<DesktopExclusiveRestoreResult>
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
  copyText?: (text: string) => Promise<{ ok: boolean }>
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

  async switchEnvironment(
    environment: DesktopActiveEnvironment,
  ): Promise<DesktopBackendStatus | null> {
    if (!window.smartretailDesktop?.switchEnvironment) return null
    return window.smartretailDesktop.switchEnvironment(environment)
  },

  async reloadWindow(): Promise<boolean> {
    if (!window.smartretailDesktop?.reloadWindow) return false
    return window.smartretailDesktop.reloadWindow()
  },

  async selectBackupDirectory(): Promise<{ canceled: boolean; path: string | null }> {
    if (!window.smartretailDesktop?.selectBackupDirectory) return { canceled: true, path: null }
    return window.smartretailDesktop.selectBackupDirectory()
  },

  async selectAndVerifyBackupFile(): Promise<DesktopExternalBackupPickResult> {
    if (!window.smartretailDesktop?.selectAndVerifyBackupFile) {
      return { canceled: true, candidateToken: null, filename: null, verification: null }
    }
    return window.smartretailDesktop.selectAndVerifyBackupFile()
  },

  async restoreBackupExclusive(payload: {
    source: 'internal' | 'external'
    filename?: string
    candidateToken?: string
    confirmPhrase: 'RESTORE'
    allowDifferentInstance?: boolean
    recoveryCredentials?: { email: string; password: string }
  }): Promise<DesktopExclusiveRestoreResult> {
    if (!window.smartretailDesktop?.restoreBackupExclusive) {
      return {
        ok: false,
        error: 'Exclusive restore bridge is unavailable outside desktop runtime.',
        backendStatus: {
          phase: 'error',
          databaseStatus: 'unreachable',
          port: null,
          apiOrigin: null,
          errorMessage: 'Unavailable',
          logs: [],
        },
      }
    }
    return window.smartretailDesktop.restoreBackupExclusive(payload)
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

  async copyText(text: string): Promise<boolean> {
    if (!window.smartretailDesktop?.copyText) return false
    try {
      const res = await window.smartretailDesktop.copyText(text)
      return Boolean(res?.ok)
    } catch {
      return false
    }
  },

  subscribeBackendStatus(callback: (status: DesktopBackendStatus) => void): () => void {
    if (!window.smartretailDesktop?.onBackendStatus) return () => {}
    return window.smartretailDesktop.onBackendStatus(callback)
  },
}

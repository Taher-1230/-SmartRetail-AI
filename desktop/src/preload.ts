import { contextBridge, ipcRenderer, type IpcRendererEvent } from 'electron'

const BRIDGE_API = {
  isDesktop: true as const,

  getRuntimeInfo(): Promise<unknown> {
    return ipcRenderer.invoke('desktop:getRuntimeInfo')
  },

  restartBackend(): Promise<unknown> {
    return ipcRenderer.invoke('desktop:restartBackend')
  },

  switchEnvironment(environment: 'production' | 'demo'): Promise<unknown> {
    return ipcRenderer.invoke('desktop:switchEnvironment', { environment })
  },

  reloadWindow(): Promise<unknown> {
    return ipcRenderer.invoke('desktop:reloadWindow')
  },

  selectBackupDirectory(): Promise<unknown> {
    return ipcRenderer.invoke('desktop:selectBackupDirectory')
  },

  selectAndVerifyBackupFile(): Promise<unknown> {
    return ipcRenderer.invoke('desktop:selectAndVerifyBackupFile')
  },

  restoreBackupExclusive(payload: {
    source: 'internal' | 'external'
    filename?: string
    candidateToken?: string
    confirmPhrase: 'RESTORE'
    allowDifferentInstance?: boolean
    recoveryCredentials?: { email: string; password: string }
  }): Promise<unknown> {
    return ipcRenderer.invoke('desktop:restoreBackupExclusive', payload)
  },

  listPrinters(): Promise<unknown> {
    return ipcRenderer.invoke('desktop:listPrinters')
  },

  updatePrinterPreferences(prefs: {
    defaultReceiptPrinter?: string | null
    defaultBarcodePrinter?: string | null
  }): Promise<unknown> {
    return ipcRenderer.invoke('desktop:updatePrinterPreferences', prefs)
  },

  printDocument(payload: unknown, options?: unknown): Promise<unknown> {
    return ipcRenderer.invoke('desktop:printDocument', { payload, options })
  },

  saveDocumentPdf(payload: unknown, filename: string): Promise<unknown> {
    return ipcRenderer.invoke('desktop:saveDocumentPdf', { payload, filename })
  },

  copyText(text: string): Promise<unknown> {
    return ipcRenderer.invoke('desktop:copyText', { text })
  },

  onBackendStatus(callback: (status: unknown) => void): () => void {
    const handler = (_event: IpcRendererEvent, status: unknown) => {
      callback(status)
    }
    ipcRenderer.on('desktop:backendStatus', handler)
    return () => {
      ipcRenderer.removeListener('desktop:backendStatus', handler)
    }
  },
}

contextBridge.exposeInMainWorld('smartretailDesktop', BRIDGE_API)

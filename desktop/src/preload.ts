import { contextBridge, ipcRenderer, type IpcRendererEvent } from 'electron'

const BRIDGE_API = {
  isDesktop: true as const,

  getRuntimeInfo(): Promise<unknown> {
    return ipcRenderer.invoke('desktop:getRuntimeInfo')
  },

  restartBackend(): Promise<unknown> {
    return ipcRenderer.invoke('desktop:restartBackend')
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

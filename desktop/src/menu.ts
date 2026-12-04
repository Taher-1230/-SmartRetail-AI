import { app, type BrowserWindow, dialog, Menu, type MenuItemConstructorOptions } from 'electron'

export function buildDesktopApplicationMenu(deps: {
  getMainWindow: () => BrowserWindow | null
  onRestartBackend: () => void
}): void {
  const navigateTo = (routePath: string) => {
    const win = deps.getMainWindow()
    if (!win || win.isDestroyed()) return
    const current = win.webContents.getURL()
    try {
      const parsed = new URL(current)
      void win.loadURL(`${parsed.origin}${routePath}`)
    } catch {
      // Ignore if splash is still showing
    }
  }

  const template: MenuItemConstructorOptions[] = [
    {
      label: 'File',
      submenu: [
        { label: 'Overview', click: () => navigateTo('/') },
        { label: 'Point of Sale', accelerator: 'CmdOrCtrl+P', click: () => navigateTo('/pos') },
        { label: 'Settings', click: () => navigateTo('/settings') },
        { type: 'separator' },
        { role: 'quit', label: 'Exit SmartRetail' },
      ],
    },
    {
      label: 'Operations',
      submenu: [
        { label: 'Products & Barcodes', click: () => navigateTo('/products') },
        { label: 'Inventory', click: () => navigateTo('/inventory') },
        { label: 'Suppliers', click: () => navigateTo('/suppliers') },
        { label: 'Purchases', click: () => navigateTo('/purchases') },
        { label: 'Transactions & Returns', click: () => navigateTo('/transactions') },
        { label: 'Business Insights', click: () => navigateTo('/business-insights') },
      ],
    },
    {
      label: 'View',
      submenu: [
        { role: 'reload' },
        { role: 'resetZoom' },
        { role: 'zoomIn' },
        { role: 'zoomOut' },
        { type: 'separator' },
        { role: 'togglefullscreen' },
        ...(!app.isPackaged ? [{ role: 'toggleDevTools' as const }] : []),
      ],
    },
    {
      label: 'System',
      submenu: [
        { label: 'Restart Local Backend', click: deps.onRestartBackend },
      ],
    },
    {
      label: 'Help',
      submenu: [
        {
          label: 'About SmartRetail',
          click: () => {
            const win = deps.getMainWindow()
            const opts = {
              type: 'info' as const,
              title: 'About SmartRetail',
              message: `SmartRetail Desktop (${app.getVersion()})`,
              detail: [
                'Windows Desktop Edition (Development Preview)',
                'Electron + React + FastAPI Local Loopback Architecture',
                `Platform: ${process.platform} (${process.arch})`,
              ].join('\n'),
              buttons: ['OK'],
            }
            if (win && !win.isDestroyed()) {
              void dialog.showMessageBox(win, opts)
            } else {
              void dialog.showMessageBox(opts)
            }
          },
        },
      ],
    },
  ]

  Menu.setApplicationMenu(Menu.buildFromTemplate(template))
}

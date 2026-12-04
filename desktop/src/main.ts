import { app, type BrowserWindow, safeStorage, session } from 'electron'
import * as path from 'node:path'
import {
  loadOrCreateDpapiJwtSecret,
  readActiveEnvironment,
  readOptionalDesktopDatabaseUrl,
  resolveDesktopAppPaths,
} from './app-paths'
import { BackendManager } from './backend-manager'
import { registerDesktopIpcHandlers } from './ipc-handlers'
import { buildDesktopApplicationMenu } from './menu'
import { type LoopbackStaticServer, startLoopbackStaticServer } from './static-server'
import {
  buildSplashDataUrl,
  createMainDesktopWindow,
  resolveDesktopAssetPath,
} from './window-manager'

const gotLock = app.requestSingleInstanceLock()
if (!gotLock) {
  app.quit()
}

let mainWindow: BrowserWindow | null = null
let backendManager: BackendManager | null = null
let staticServer: LoopbackStaticServer | null = null
let isQuitting = false

function attachLoopbackSecurityHooks(options: {
  getMainWindow: () => BrowserWindow | null
  getBackendManager: () => BackendManager | null
}): void {
  const desktopSession = session.fromPartition('persist:smartretail-desktop')

  desktopSession.webRequest.onBeforeSendHeaders((details, callback) => {
    const bm = options.getBackendManager()
    const win = options.getMainWindow()
    const apiOrigin = bm?.getApiOrigin()

    if (!bm || !apiOrigin || !win || win.isDestroyed()) {
      callback({ requestHeaders: details.requestHeaders })
      return
    }

    let reqUrl: URL
    try {
      reqUrl = new URL(details.url)
    } catch {
      callback({ cancel: true })
      return
    }

    // Only inject per-launch desktop secret on requests from our exact main window targeting our exact backend origin
    if (reqUrl.origin === apiOrigin && details.webContentsId === win.webContents.id) {
      if (reqUrl.pathname.startsWith('/_internal/')) {
        callback({ cancel: true })
        return
      }
      const nextHeaders = {
        ...details.requestHeaders,
        'X-SmartRetail-Desktop-Token': bm.getLaunchToken(),
      }
      callback({ requestHeaders: nextHeaders })
      return
    }

    // Scrub any stray token header on non-matching destinations
    const cleanHeaders = { ...details.requestHeaders }
    delete cleanHeaders['X-SmartRetail-Desktop-Token']
    delete cleanHeaders['x-smartretail-desktop-token']
    callback({ requestHeaders: cleanHeaders })
  })

  // Strip unexpected redirects from local backend so tokens/cookies never forward off-origin
  desktopSession.webRequest.onHeadersReceived((details, callback) => {
    const apiOrigin = options.getBackendManager()?.getApiOrigin()
    if (apiOrigin && details.url.startsWith(apiOrigin) && details.statusCode >= 300 && details.statusCode < 400) {
      callback({ cancel: true })
      return
    }
    callback({ responseHeaders: details.responseHeaders })
  })
}

async function bootstrapDesktop(): Promise<void> {
  const appPaths = resolveDesktopAppPaths({
    isPackaged: app.isPackaged,
    nodeEnv: process.env.NODE_ENV,
    explicitRoot: process.env.SMARTRETAIL_DATA_DIR,
  })

  let activeApiOrigin: string | null = null
  let uiOrigin = process.env.SMARTRETAIL_DEV_UI_ORIGIN || 'http://127.0.0.1:5173'

  if (app.isPackaged || process.env.SMARTRETAIL_SERVE_DIST === '1') {
    const distDir = app.isPackaged
      ? path.join(process.resourcesPath, 'frontend')
      : path.resolve(__dirname, '..', '..', 'frontend', 'dist')

    staticServer = await startLoopbackStaticServer({
      distDir,
      getApiOrigin: () => activeApiOrigin,
    })
    uiOrigin = staticServer.origin
  }

  const backendTarget = app.isPackaged
    ? path.join(process.resourcesPath, 'backend', 'smartretail-backend.exe')
    : path.resolve(__dirname, '..', '..', 'backend')

  const explicitDbUrl = readOptionalDesktopDatabaseUrl(appPaths.config)
  const initialEnv = readActiveEnvironment(appPaths.config)

  backendManager = new BackendManager({
    isPackaged: app.isPackaged,
    backendDirOrExe: backendTarget,
    dataDir: appPaths.root,
    logFilePath: path.join(appPaths.logs, 'desktop-backend.log'),
    allowedUiOrigin: uiOrigin,
    databaseUrl: app.isPackaged ? explicitDbUrl : explicitDbUrl || undefined,
    activeEnvironment: initialEnv,
    jwtSecretProvider: (env) =>
      loadOrCreateDpapiJwtSecret({
        configDir: appPaths.config,
        activeEnvironment: env,
        safeStorage,
      }),
    onStatusChange: (status) => {
      activeApiOrigin = status.apiOrigin
      if (mainWindow && !mainWindow.isDestroyed()) {
        mainWindow.webContents.send('desktop:backendStatus', status)
      }
    },
  })

  attachLoopbackSecurityHooks({
    getMainWindow: () => mainWindow,
    getBackendManager: () => backendManager,
  })

  const iconPath = resolveDesktopAssetPath(app.isPackaged, 'icon.ico')
  const preloadPath = path.join(__dirname, 'preload.js')

  mainWindow = createMainDesktopWindow({
    appPaths,
    preloadPath,
    iconPath,
    uiOrigin,
  })

  registerDesktopIpcHandlers({
    getMainWindow: () => mainWindow,
    expectedUiOrigin: uiOrigin,
    backendManager,
    appPaths,
  })

  buildDesktopApplicationMenu({
    getMainWindow: () => mainWindow,
    onRestartBackend: () => {
      void (async () => {
        const manager = backendManager
        const next = manager ? await manager.runExclusiveLifecycle(() => manager.start()).catch(() => null) : null
        if (next?.phase === 'ready' && mainWindow && !mainWindow.isDestroyed()) {
          await mainWindow.loadURL(uiOrigin)
        }
      })()
    },
  })

  mainWindow.on('closed', () => {
    mainWindow = null
  })

  await mainWindow.loadURL(buildSplashDataUrl())
  const status = await backendManager.start()
  activeApiOrigin = status.apiOrigin

  if (mainWindow && !mainWindow.isDestroyed()) {
    await mainWindow.loadURL(uiOrigin)
  }
}

app.on('second-instance', () => {
  if (!mainWindow) return
  if (mainWindow.isMinimized()) mainWindow.restore()
  mainWindow.focus()
})

app.whenReady().then(() => {
  void bootstrapDesktop()
})

app.on('before-quit', (event) => {
  if (isQuitting) return
  event.preventDefault()
  isQuitting = true

  void (async () => {
    try {
      await backendManager?.settleLifecycle()
      await backendManager?.stop()
    } finally {
      await staticServer?.close()
      app.exit(0)
    }
  })()
})

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') {
    app.quit()
  }
})

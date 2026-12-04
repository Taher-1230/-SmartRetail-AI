import { app, BrowserWindow, screen, session } from 'electron'
import * as path from 'node:path'
import {
  type DesktopAppPaths,
  type DesktopWindowBounds,
  loadDesktopPreferences,
  saveDesktopPreferences,
} from './app-paths'

export function clampWindowBoundsToDisplays(
  bounds: DesktopWindowBounds,
  displays: Array<{ workArea: { x: number; y: number; width: number; height: number } }>,
): DesktopWindowBounds {
  const width = Math.max(1024, Math.round(bounds.width || 1280))
  const height = Math.max(680, Math.round(bounds.height || 820))

  if (
    typeof bounds.x !== 'number' ||
    typeof bounds.y !== 'number' ||
    displays.length === 0
  ) {
    return { width, height, isMaximized: Boolean(bounds.isMaximized) }
  }

  const fitsAnyDisplay = displays.some((d) => {
    const wa = d.workArea
    const overlapX = Math.min(bounds.x! + width, wa.x + wa.width) - Math.max(bounds.x!, wa.x)
    const overlapY = Math.min(bounds.y! + height, wa.y + wa.height) - Math.max(bounds.y!, wa.y)
    return overlapX >= 200 && overlapY >= 150
  })

  if (!fitsAnyDisplay) {
    const primary = displays[0].workArea
    return {
      width: Math.min(width, primary.width),
      height: Math.min(height, primary.height),
      isMaximized: Boolean(bounds.isMaximized),
    }
  }

  return {
    x: bounds.x,
    y: bounds.y,
    width,
    height,
    isMaximized: Boolean(bounds.isMaximized),
  }
}

export function isNavigationAllowed(targetUrl: string, allowedUiOrigin: string): boolean {
  try {
    const parsed = new URL(targetUrl)
    return parsed.origin === allowedUiOrigin
  } catch {
    return false
  }
}

export function buildSplashDataUrl(): string {
  const html = `<!doctype html>
<html>
<head>
<meta charset="utf-8" />
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline';" />
<title>SmartRetail — Starting</title>
<style>
  body { margin:0; height:100vh; display:flex; align-items:center; justify-content:center;
         background:#0f172a; color:#f8fafc; font-family:system-ui,-apple-system,'Segoe UI',sans-serif; }
  .card { text-align:center; padding:32px 40px; border-radius:12px; border:1px solid #1e293b; background:#111c33; }
  .badge { display:inline-block; padding:4px 10px; border-radius:999px; background:#059669; font-size:11px; font-weight:700; letter-spacing:.08em; text-transform:uppercase; margin-bottom:14px; }
  h1 { margin:0 0 6px; font-size:20px; font-weight:700; }
  p { margin:0; font-size:13px; color:#94a3b8; }
</style>
</head>
<body>
  <div class="card">
    <div class="badge">Desktop Edition</div>
    <h1>SmartRetail</h1>
    <p>Initializing local retail service and security checks...</p>
  </div>
</body>
</html>`
  return `data:text/html;charset=utf-8,${encodeURIComponent(html)}`
}

export function createMainDesktopWindow(options: {
  appPaths: DesktopAppPaths
  preloadPath: string
  iconPath: string
  uiOrigin: string
}): BrowserWindow {
  const prefs = loadDesktopPreferences(options.appPaths.config)
  const safeBounds = clampWindowBoundsToDisplays(prefs.windowBounds, screen.getAllDisplays())

  // Dedicated session partition keeps cookies isolated from external Chromium/browser profiles
  const desktopSession = session.fromPartition('persist:smartretail-desktop')
  desktopSession.setPermissionRequestHandler((_webContents, _permission, callback) => {
    callback(false)
  })

  const win = new BrowserWindow({
    title: 'SmartRetail',
    icon: options.iconPath,
    width: safeBounds.width,
    height: safeBounds.height,
    x: safeBounds.x,
    y: safeBounds.y,
    minWidth: 1024,
    minHeight: 680,
    backgroundColor: '#0F172A',
    show: false,
    webPreferences: {
      preload: options.preloadPath,
      session: desktopSession,
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
      webSecurity: true,
      allowRunningInsecureContent: false,
      devTools: !app.isPackaged,
    },
  })

  if (safeBounds.isMaximized) {
    win.maximize()
  }

  win.once('ready-to-show', () => {
    win.show()
  })

  // Prevent arbitrary navigation or new popup windows from privileged app renderer
  win.webContents.setWindowOpenHandler(() => ({ action: 'deny' }))
  win.webContents.on('will-navigate', (event, targetUrl) => {
    if (!isNavigationAllowed(targetUrl, options.uiOrigin) && !targetUrl.startsWith('data:text/html')) {
      event.preventDefault()
    }
  })

  const persistBounds = () => {
    if (win.isDestroyed()) return
    const latest = loadDesktopPreferences(options.appPaths.config)
    const isMax = win.isMaximized()
    const current = isMax ? win.getNormalBounds() : win.getBounds()
    saveDesktopPreferences(options.appPaths.config, {
      ...latest,
      windowBounds: {
        x: current.x,
        y: current.y,
        width: Math.max(1024, current.width),
        height: Math.max(680, current.height),
        isMaximized: isMax,
      },
    })
  }

  win.on('resize', persistBounds)
  win.on('move', persistBounds)
  win.on('close', persistBounds)

  return win
}

export function resolveDesktopAssetPath(isPackaged: boolean, filename: string): string {
  if (isPackaged) {
    return path.join(process.resourcesPath, 'assets', filename)
  }
  return path.resolve(__dirname, '..', 'assets', filename)
}

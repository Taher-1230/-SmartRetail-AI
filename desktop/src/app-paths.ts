import * as crypto from 'node:crypto'
import * as fs from 'node:fs'
import * as path from 'node:path'

export type DesktopActiveEnvironment = 'production' | 'demo'

export interface SafeStorageLike {
  isEncryptionAvailable(): boolean
  encryptString(plainText: string): Buffer
  decryptString(encrypted: Buffer): string
}

export interface DesktopAppPaths {
  bucket: 'dev' | 'test' | 'app'
  root: string
  data: string
  config: string
  logs: string
  backups: string
  exports: string
  media: string
  ml: string
}

export interface DesktopWindowBounds {
  x?: number
  y?: number
  width: number
  height: number
  isMaximized?: boolean
}

export interface DesktopPreferences {
  defaultReceiptPrinter: string | null
  defaultBarcodePrinter: string | null
  silentPrintEnabled: boolean
  windowBounds: DesktopWindowBounds
}

const DEFAULT_PREFS: DesktopPreferences = {
  defaultReceiptPrinter: null,
  defaultBarcodePrinter: null,
  silentPrintEnabled: false,
  windowBounds: {
    width: 1280,
    height: 820,
    isMaximized: false,
  },
}

export function resolveDesktopBucket(options: {
  isPackaged: boolean
  nodeEnv?: string
}): 'dev' | 'test' | 'app' {
  if (options.nodeEnv === 'test' || (!options.nodeEnv && process.env.VITEST === 'true')) {
    return 'test'
  }
  return options.isPackaged ? 'app' : 'dev'
}

export function resolveDesktopAppPaths(options: {
  isPackaged: boolean
  nodeEnv?: string
  explicitRoot?: string
  localAppDataDir?: string
}): DesktopAppPaths {
  const bucket = resolveDesktopBucket({ isPackaged: options.isPackaged, nodeEnv: options.nodeEnv })
  const baseRoot =
    options.explicitRoot && options.explicitRoot.trim()
      ? path.resolve(options.explicitRoot.trim())
      : path.join(
          options.localAppDataDir ||
            process.env.LOCALAPPDATA ||
            process.env.APPDATA ||
            path.join(process.env.USERPROFILE || process.cwd(), 'AppData', 'Local'),
          'SmartRetail',
          bucket,
        )

  const paths: DesktopAppPaths = {
    bucket,
    root: baseRoot,
    data: path.join(baseRoot, 'data'),
    config: path.join(baseRoot, 'config'),
    logs: path.join(baseRoot, 'logs'),
    backups: path.join(baseRoot, 'backups'),
    exports: path.join(baseRoot, 'exports'),
    media: path.join(baseRoot, 'media'),
    ml: path.join(baseRoot, 'ml'),
  }

  for (const dir of [
    paths.root,
    paths.data,
    paths.config,
    paths.logs,
    paths.backups,
    paths.exports,
    paths.media,
    paths.ml,
  ]) {
    fs.mkdirSync(dir, { recursive: true })
  }

  return paths
}

export function loadDesktopPreferences(configDir: string): DesktopPreferences {
  const filePath = path.join(configDir, 'desktop-config.json')
  try {
    if (!fs.existsSync(filePath)) return { ...DEFAULT_PREFS, windowBounds: { ...DEFAULT_PREFS.windowBounds } }
    const raw = JSON.parse(fs.readFileSync(filePath, 'utf-8')) as Partial<DesktopPreferences>
    return {
      defaultReceiptPrinter:
        typeof raw.defaultReceiptPrinter === 'string' && raw.defaultReceiptPrinter.trim()
          ? raw.defaultReceiptPrinter.trim()
          : null,
      defaultBarcodePrinter:
        typeof raw.defaultBarcodePrinter === 'string' && raw.defaultBarcodePrinter.trim()
          ? raw.defaultBarcodePrinter.trim()
          : null,
      silentPrintEnabled: false, // Safety guardrail: remain false until hardware verified
      windowBounds: {
        width:
          typeof raw.windowBounds?.width === 'number' && raw.windowBounds.width >= 1024
            ? Math.round(raw.windowBounds.width)
            : DEFAULT_PREFS.windowBounds.width,
        height:
          typeof raw.windowBounds?.height === 'number' && raw.windowBounds.height >= 680
            ? Math.round(raw.windowBounds.height)
            : DEFAULT_PREFS.windowBounds.height,
        x: typeof raw.windowBounds?.x === 'number' ? Math.round(raw.windowBounds.x) : undefined,
        y: typeof raw.windowBounds?.y === 'number' ? Math.round(raw.windowBounds.y) : undefined,
        isMaximized: Boolean(raw.windowBounds?.isMaximized),
      },
    }
  } catch {
    return { ...DEFAULT_PREFS, windowBounds: { ...DEFAULT_PREFS.windowBounds } }
  }
}

export function saveDesktopPreferences(configDir: string, prefs: DesktopPreferences): void {
  fs.mkdirSync(configDir, { recursive: true })
  const filePath = path.join(configDir, 'desktop-config.json')
  // Never store sensitive DB URLs or session tokens inside desktop-config.json
  const safePayload: DesktopPreferences = {
    defaultReceiptPrinter: prefs.defaultReceiptPrinter,
    defaultBarcodePrinter: prefs.defaultBarcodePrinter,
    silentPrintEnabled: Boolean(prefs.silentPrintEnabled),
    windowBounds: prefs.windowBounds,
  }
  fs.writeFileSync(filePath, JSON.stringify(safePayload, null, 2), 'utf-8')
}

export function readOptionalDesktopDatabaseUrl(configDir: string): string {
  const envOverride = (process.env.SMARTRETAIL_DATABASE_URL || '').trim()
  if (envOverride) return envOverride

  // Support explicit local non-repo DB configuration placed by admin inside AppData/config
  const dbCfgPath = path.join(configDir, 'database.json')
  try {
    if (!fs.existsSync(dbCfgPath)) return ''
    const parsed = JSON.parse(fs.readFileSync(dbCfgPath, 'utf-8')) as { databaseUrl?: string }
    return typeof parsed.databaseUrl === 'string' ? parsed.databaseUrl.trim() : ''
  } catch {
    return ''
  }
}

export function resolveEnvironmentSubpaths(
  basePaths: DesktopAppPaths,
  activeEnv: DesktopActiveEnvironment,
): { envRoot: string; data: string; backups: string; staging: string; exports: string; logs: string } {
  const envRoot = activeEnv === 'demo' ? path.join(basePaths.root, 'demo') : basePaths.root
  const subpaths = {
    envRoot,
    data: path.join(envRoot, 'data'),
    backups: path.join(envRoot, 'backups'),
    staging: path.join(envRoot, 'staging'),
    exports: path.join(envRoot, 'exports'),
    logs: path.join(envRoot, 'logs'),
  }
  for (const dir of Object.values(subpaths)) {
    fs.mkdirSync(dir, { recursive: true })
  }
  return subpaths
}

export function readActiveEnvironment(configDir: string): DesktopActiveEnvironment {
  const envFile = path.join(configDir, 'active-env.json')
  try {
    if (!fs.existsSync(envFile)) return 'production'
    const parsed = JSON.parse(fs.readFileSync(envFile, 'utf-8')) as { activeEnvironment?: string }
    return parsed.activeEnvironment === 'demo' ? 'demo' : 'production'
  } catch {
    return 'production'
  }
}

export function writeActiveEnvironment(
  configDir: string,
  activeEnvironment: DesktopActiveEnvironment,
): void {
  fs.mkdirSync(configDir, { recursive: true })
  const envFile = path.join(configDir, 'active-env.json')
  fs.writeFileSync(
    envFile,
    JSON.stringify({ activeEnvironment }, null, 2),
    'utf-8',
  )
}

export function loadOrCreateDpapiJwtSecret(options: {
  configDir: string
  activeEnvironment: DesktopActiveEnvironment
  safeStorage: SafeStorageLike
  rotate?: boolean
}): string {
  const { configDir, activeEnvironment, safeStorage, rotate = false } = options
  if (!safeStorage.isEncryptionAvailable()) {
    throw new Error(
      'Windows DPAPI secure storage is unavailable on this system. Refusing to store signing secrets in plaintext.',
    )
  }

  fs.mkdirSync(configDir, { recursive: true })
  const secretFile = path.join(configDir, `jwt-secret-${activeEnvironment}.dpapi`)

  if (!rotate && fs.existsSync(secretFile)) {
    const encryptedBuf = fs.readFileSync(secretFile)
    const decrypted = safeStorage.decryptString(encryptedBuf).trim()
    if (!/^[a-f0-9]{64,}$/i.test(decrypted)) {
      throw new Error(`Stored DPAPI signing secret for ${activeEnvironment} failed format validation.`)
    }
    return decrypted
  }

  const freshSecret = crypto.randomBytes(32).toString('hex')
  const encrypted = safeStorage.encryptString(freshSecret)
  const tmpFile = `${secretFile}.tmp`
  fs.writeFileSync(tmpFile, encrypted)
  fs.renameSync(tmpFile, secretFile)
  return freshSecret
}

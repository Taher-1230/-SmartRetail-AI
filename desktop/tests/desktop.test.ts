import * as crypto from 'node:crypto'
import * as fs from 'node:fs'
import * as http from 'node:http'
import * as os from 'node:os'
import * as path from 'node:path'
import { describe, expect, it, vi } from 'vitest'

vi.mock('electron', () => ({
  app: { isPackaged: false, getVersion: () => '0.1.0' },
  BrowserWindow: class {},
  dialog: { showSaveDialog: vi.fn() },
  ipcMain: { handle: vi.fn(), removeHandler: vi.fn() },
  screen: { getAllDisplays: () => [] },
  session: { fromPartition: () => ({ setPermissionRequestHandler: vi.fn() }) },
}))
import {
  loadDesktopPreferences,
  loadOrCreateDpapiJwtSecret,
  readActiveEnvironment,
  resolveDesktopAppPaths,
  resolveDesktopBucket,
  resolveEnvironmentSubpaths,
  saveDesktopPreferences,
  writeActiveEnvironment,
} from '../src/app-paths'
import {
  BackendManager,
  findFreeLoopbackPort,
  sanitizeDiagnosticText,
  verifyHealthChallengeProof,
} from '../src/backend-manager'
import { renderCode128BSvg } from '../src/code128'
import { ALLOWED_IPC_CHANNELS, assertTrustedIpcSender, isTrustedSenderUrl } from '../src/ipc-handlers'
import { buildIsolatedPrintHtml, escapeHtml, PrintPayloadSchema } from '../src/printer-manager'
import {
  buildDesktopCspHeader,
  resolveSafeStaticAssetPath,
  startLoopbackStaticServer,
} from '../src/static-server'
import { clampWindowBoundsToDisplays, isNavigationAllowed } from '../src/window-manager'

describe('Desktop AppData & Preferences Isolation', () => {
  it('separates dev, test, and installed buckets cleanly', () => {
    const tmpBase = fs.mkdtempSync(path.join(os.tmpdir(), 'sr-paths-'))
    try {
      expect(resolveDesktopBucket({ isPackaged: false, nodeEnv: 'development' })).toBe('dev')
      expect(resolveDesktopBucket({ isPackaged: false, nodeEnv: 'test' })).toBe('test')
      expect(resolveDesktopBucket({ isPackaged: true, nodeEnv: 'production' })).toBe('app')

      const custom = resolveDesktopAppPaths({ isPackaged: true, explicitRoot: path.join(tmpBase, 'app') })
      expect(fs.existsSync(custom.data)).toBe(true)
      expect(fs.existsSync(custom.logs)).toBe(true)
      expect(fs.existsSync(custom.backups)).toBe(true)

      saveDesktopPreferences(custom.config, {
        defaultReceiptPrinter: 'EPSON-TM-T82',
        defaultBarcodePrinter: null,
        silentPrintEnabled: true, // Loaded safely as false until hardware verified
        windowBounds: { width: 1200, height: 800, isMaximized: false },
      })
      const loaded = loadDesktopPreferences(custom.config)
      expect(loaded.defaultReceiptPrinter).toBe('EPSON-TM-T82')
      expect(loaded.silentPrintEnabled).toBe(false)
    } finally {
      fs.rmSync(tmpBase, { recursive: true, force: true })
    }
  })
})

describe('Desktop Security, CSP, IPC, Navigation & Static Server', () => {
  it('verifies backend health HMAC challenge proof and rejects impersonators', () => {
    const token = crypto.randomBytes(32).toString('hex')
    const nonce = crypto.randomBytes(16).toString('hex')
    const validProof = crypto.createHmac('sha256', token).update(nonce, 'utf-8').digest('hex')

    expect(verifyHealthChallengeProof(token, nonce, validProof)).toBe(true)
    expect(verifyHealthChallengeProof(token, nonce, '0'.repeat(64))).toBe(false)
    expect(verifyHealthChallengeProof(token, nonce, undefined)).toBe(false)
  })

  it('scrubs database URLs, JWTs, cookies, and desktop tokens from diagnostic logs', () => {
    const raw =
      'ERROR postgresql+psycopg://admin:Pass123@aws-1.pooler.supabase.com:5432/db Bearer eyJ123 smartretail_access_token=abc; x-smartretail-desktop-token: deadbeef'
    const clean = sanitizeDiagnosticText(raw)
    expect(clean).not.toContain('Pass123')
    expect(clean).not.toContain('eyJ123')
    expect(clean).not.toContain('abc')
    expect(clean).not.toContain('deadbeef')
  })

  it('enforces restrictive offline CSP and path traversal defenses on loopback server', async () => {
    const tmpDist = fs.mkdtempSync(path.join(os.tmpdir(), 'sr-dist-'))
    fs.writeFileSync(path.join(tmpDist, 'index.html'), '<!doctype html><html><body>OK</body></html>')
    try {
      const csp = buildDesktopCspHeader('http://127.0.0.1:45123')
      expect(csp).toContain("default-src 'self'")
      expect(csp).toContain("connect-src 'self' http://127.0.0.1:45123")
      expect(csp).not.toContain('googleapis.com')
      expect(csp).not.toContain('unsafe-eval')

      expect(resolveSafeStaticAssetPath(tmpDist, '/../../Windows/win.ini')).toBeNull()
      expect(resolveSafeStaticAssetPath(tmpDist, '/index.html')).toContain('index.html')

      let currentApiOrigin = 'http://127.0.0.1:45123'
      const srv = await startLoopbackStaticServer({
        distDir: tmpDist,
        getApiOrigin: () => currentApiOrigin,
      })
      try {
        const res = await new Promise<{
          status: number
          csp: string | string[] | undefined
          cache: string | string[] | undefined
        }>((resolve) => {
          http.get(`${srv.origin}/pos`, (r) => {
            r.resume()
            resolve({
              status: r.statusCode ?? 0,
              csp: r.headers['content-security-policy'],
              cache: r.headers['cache-control'],
            })
          })
        })
        expect(res.status).toBe(200)
        expect(String(res.csp)).toContain("connect-src 'self' http://127.0.0.1:45123")
        expect(String(res.cache)).toBe('no-store')

        // Simulate environment switch restarting backend on a new ephemeral loopback port + reloadWindow()
        currentApiOrigin = 'http://127.0.0.1:45999'
        const resAfterReload = await new Promise<{ status: number; csp: string | string[] | undefined }>(
          (resolve) => {
            http.get(`${srv.origin}/`, (r) => {
              r.resume()
              resolve({ status: r.statusCode ?? 0, csp: r.headers['content-security-policy'] })
            })
          },
        )
        expect(resAfterReload.status).toBe(200)
        expect(String(resAfterReload.csp)).toContain("connect-src 'self' http://127.0.0.1:45999")
        expect(String(resAfterReload.csp)).not.toContain('45123')
      } finally {
        await srv.close()
      }
    } finally {
      fs.rmSync(tmpDist, { recursive: true, force: true })
    }
  })

  it('rejects untrusted IPC sender frames and unauthorized navigation URLs', () => {
    const trusted = 'http://127.0.0.1:5173'
    expect(isTrustedSenderUrl('http://127.0.0.1:5173/pos', trusted)).toBe(true)
    expect(isTrustedSenderUrl('https://evil.example/pos', trusted)).toBe(false)
    expect(isTrustedSenderUrl('file:///C:/evil.html', trusted)).toBe(false)

    expect(() =>
      assertTrustedIpcSender({ senderFrame: { url: 'https://evil.example' } } as never, trusted),
    ).toThrow(/untrusted/i)

    expect(isNavigationAllowed('http://127.0.0.1:5173/products', trusted)).toBe(true)
    expect(isNavigationAllowed('https://example.com', trusted)).toBe(false)
  })

  it('clamps off-screen saved window bounds safely to active display workArea', () => {
    const displays = [{ workArea: { x: 0, y: 0, width: 1920, height: 1040 } }]
    const clamped = clampWindowBoundsToDisplays(
      { x: 5000, y: 3000, width: 1280, height: 800, isMaximized: false },
      displays,
    )
    expect(clamped.x).toBeUndefined()
    expect(clamped.width).toBe(1280)
  })

  it('allocates free loopback ports reliably without shell execution', async () => {
    const port = await findFreeLoopbackPort()
    expect(port).toBeGreaterThanOrEqual(1024)
    expect(port).toBeLessThanOrEqual(65535)
  })

  it('validates isolated print payloads and escapes HTML safely', () => {
    expect(escapeHtml('<script>alert(1)</script>')).toBe('&lt;script&gt;alert(1)&lt;/script&gt;')
    const svg = renderCode128BSvg('JC-100001')
    expect(svg).toContain('<svg')
    expect(svg).toContain('<rect')

    const parsed = PrintPayloadSchema.parse({
      kind: 'barcode',
      size: '40x25',
      storeName: 'Janta Creation <Test>',
      showPrice: true,
      items: [{ name: 'Cabin Trolley', sku: 'JC-1', barcode: 'JC-100001', sellingPrice: 2499, copies: 2 }],
    })
    const html = buildIsolatedPrintHtml(parsed)
    expect(html).toContain('Janta Creation &lt;Test&gt;')
    expect(html).toContain("default-src 'none'")
    expect(html).toContain('40mm')
  })

  it('persists DPAPI JWT secrets per environment and fails closed when DPAPI is unavailable', async () => {
    const tmpBase = fs.mkdtempSync(path.join(os.tmpdir(), 'sr-dpapi-'))
    try {
      const appPaths = resolveDesktopAppPaths({ isPackaged: true, explicitRoot: tmpBase })
      expect(readActiveEnvironment(appPaths.config)).toBe('production')
      writeActiveEnvironment(appPaths.config, 'demo')
      expect(readActiveEnvironment(appPaths.config)).toBe('demo')

      const prodSub = resolveEnvironmentSubpaths(appPaths, 'production')
      const demoSub = resolveEnvironmentSubpaths(appPaths, 'demo')
      expect(demoSub.backups).not.toBe(prodSub.backups)

      // Mock DPAPI roundtrip
      const mockSafeStorage = {
        isEncryptionAvailable: () => true,
        encryptString: (s: string) => Buffer.from(`DPAPI:${s}`, 'utf-8'),
        decryptString: (b: Buffer) => b.toString('utf-8').replace(/^DPAPI:/, ''),
      }
      const s1 = loadOrCreateDpapiJwtSecret({
        configDir: appPaths.config,
        activeEnvironment: 'production',
        safeStorage: mockSafeStorage,
      })
      const s2 = loadOrCreateDpapiJwtSecret({
        configDir: appPaths.config,
        activeEnvironment: 'production',
        safeStorage: mockSafeStorage,
      })
      const demoSecret = loadOrCreateDpapiJwtSecret({
        configDir: appPaths.config,
        activeEnvironment: 'demo',
        safeStorage: mockSafeStorage,
      })
      expect(s1).toBe(s2)
      expect(demoSecret).not.toBe(s1)

      // Refuses silent plaintext fallback when safeStorage is unavailable
      expect(() =>
        loadOrCreateDpapiJwtSecret({
          configDir: appPaths.config,
          activeEnvironment: 'production',
          safeStorage: {
            isEncryptionAvailable: () => false,
            encryptString: () => Buffer.alloc(0),
            decryptString: () => '',
          },
        }),
      ).toThrow(/dpapi|plaintext/i)

      // BackendManager surfaces fail-closed error cleanly without spawning
      const bm = new BackendManager({
        isPackaged: true,
        backendDirOrExe: path.join(tmpBase, 'missing.exe'),
        dataDir: tmpBase,
        logFilePath: path.join(appPaths.logs, 'backend.log'),
        allowedUiOrigin: 'http://127.0.0.1:5173',
        jwtSecretProvider: () => {
          throw new Error('Windows DPAPI secure storage is unavailable')
        },
      })
      const status = await bm.start()
      expect(status.phase).toBe('error')
      expect(status.errorMessage).toContain('DPAPI')

      expect(ALLOWED_IPC_CHANNELS).toContain('desktop:switchEnvironment')
      expect(ALLOWED_IPC_CHANNELS).toContain('desktop:reloadWindow')
      expect(ALLOWED_IPC_CHANNELS).toContain('desktop:restoreBackupExclusive')
    } finally {
      fs.rmSync(tmpBase, { recursive: true, force: true })
    }
  })
})

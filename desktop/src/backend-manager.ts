import { type ChildProcess, spawn, spawnSync } from 'node:child_process'
import * as crypto from 'node:crypto'
import * as fs from 'node:fs'
import * as http from 'node:http'
import * as net from 'node:net'
import * as path from 'node:path'
import { type DesktopActiveEnvironment } from './app-paths'

export type BackendLifecyclePhase =
  | 'idle'
  | 'starting'
  | 'ready'
  | 'unconfigured'
  | 'crashed'
  | 'error'
  | 'stopped'

export type BackendDatabaseHealth =
  | 'connected'
  | 'needs_setup'
  | 'recovery_required'
  | 'unconfigured'
  | 'unreachable'

export interface BackendHealthPayload {
  status: string
  database: BackendDatabaseHealth
  mode?: string
  environment?: DesktopActiveEnvironment
}

export interface BackendStatusSnapshot {
  phase: BackendLifecyclePhase
  databaseStatus: 'unknown' | BackendDatabaseHealth
  activeEnvironment: DesktopActiveEnvironment
  port: number | null
  apiOrigin: string | null
  errorMessage: string | null
  logs: string[]
}

export const DESKTOP_SESSION_COOKIE = 'smartretail_access_token'

interface NativeRestoreRequest {
  backupPath: string
  backupSha256?: string
  confirmationText: 'RESTORE'
  confirmMigration: boolean
  recoveryCredentials?: { email: string; password: string }
}

export interface BackendManagerOptions {
  isPackaged: boolean
  backendDirOrExe: string
  dataDir: string
  logFilePath: string
  allowedUiOrigin: string
  databaseUrl?: string
  activeEnvironment?: DesktopActiveEnvironment
  jwtSecretProvider?: (env: DesktopActiveEnvironment) => string
  startupTimeoutMs?: number
  onStatusChange?: (snapshot: BackendStatusSnapshot) => void
}

const REDACT_PATTERNS: RegExp[] = [
  /postgres(?:ql)?(?:\+psycopg)?:\/\/[^\s'"<>]+/gi,
  /(Bearer\s+)[A-Za-z0-9\-._~+/]+=*/gi,
  /(smartretail_access_token=)[^\s;]+/gi,
  /(x-smartretail-desktop-token[:=]\s*)[^\s'"]+/gi,
  /(JWT_SECRET_KEY[:=]\s*)[^\s'"]+/gi,
  /(DATABASE_URL[:=]\s*)[^\s'"]+/gi,
]

export function sanitizeDiagnosticText(input: string): string {
  let clean = input
  for (const pattern of REDACT_PATTERNS) {
    clean = clean.replace(pattern, '[REDACTED]')
  }
  return clean
}

export async function findFreeLoopbackPort(): Promise<number> {
  return new Promise<number>((resolve, reject) => {
    const server = net.createServer()
    server.unref()
    server.on('error', reject)
    server.listen(0, '127.0.0.1', () => {
      const addr = server.address()
      const port = addr && typeof addr === 'object' ? addr.port : 0
      server.close((err) => {
        if (err) reject(err)
        else if (!port) reject(new Error('Could not bind free loopback port.'))
        else resolve(port)
      })
    })
  })
}

export function verifyHealthChallengeProof(
  launchToken: string,
  nonce: string,
  suppliedProof: string | undefined,
): boolean {
  if (!suppliedProof || !/^[a-f0-9]{64}$/i.test(suppliedProof)) return false
  const expected = crypto
    .createHmac('sha256', launchToken)
    .update(nonce, 'utf-8')
    .digest('hex')
  const a = Buffer.from(suppliedProof.toLowerCase(), 'utf-8')
  const b = Buffer.from(expected.toLowerCase(), 'utf-8')
  return a.length === b.length && crypto.timingSafeEqual(a, b)
}

export class BackendManager {
  private readonly opts: BackendManagerOptions
  private child: ChildProcess | null = null
  private trackedPid: number | null = null
  private launchToken: string = crypto.randomBytes(32).toString('hex')
  private jwtSecret: string = ''
  private activeEnvironment: DesktopActiveEnvironment
  private currentPort: number | null = null
  private phase: BackendLifecyclePhase = 'idle'
  private databaseStatus: BackendStatusSnapshot['databaseStatus'] = 'unknown'
  private errorMessage: string | null = null
  private logs: string[] = []
  private stopping = false
  private lifecycleOperation: Promise<unknown> | null = null

  constructor(options: BackendManagerOptions) {
    this.opts = options
    this.activeEnvironment = options.activeEnvironment ?? 'production'
  }

  public getActiveEnvironment(): DesktopActiveEnvironment {
    return this.activeEnvironment
  }

  public setActiveEnvironment(env: DesktopActiveEnvironment): void {
    this.activeEnvironment = env
  }

  /** Exposed strictly to Main Process webRequest header injector — NEVER to renderer or preload. */
  public getLaunchToken(): string {
    return this.launchToken
  }

  public getApiOrigin(): string | null {
    return this.currentPort ? `http://127.0.0.1:${this.currentPort}` : null
  }

  public getStatusSnapshot(): BackendStatusSnapshot {
    return {
      phase: this.phase,
      databaseStatus: this.databaseStatus,
      activeEnvironment: this.activeEnvironment,
      port: this.currentPort,
      apiOrigin: this.getApiOrigin(),
      errorMessage: this.errorMessage,
      logs: [...this.logs],
    }
  }

  private pushLog(line: string): void {
    const trimmed = sanitizeDiagnosticText(line.trim())
    if (!trimmed) return
    this.logs.push(trimmed)
    if (this.logs.length > 80) {
      this.logs.splice(0, this.logs.length - 80)
    }
    try {
      fs.mkdirSync(path.dirname(this.opts.logFilePath), { recursive: true })
      fs.appendFileSync(this.opts.logFilePath, `${new Date().toISOString()} ${trimmed}\n`, 'utf-8')
    } catch {
      // Never crash lifecycle on log append error
    }
  }

  private emitStatus(): void {
    this.opts.onStatusChange?.(this.getStatusSnapshot())
  }

  public async runExclusiveLifecycle<T>(operation: () => Promise<T>): Promise<T> {
    if (this.lifecycleOperation) {
      throw new Error('A backend restart, environment switch, or restore is already in progress.')
    }
    const active = Promise.resolve().then(operation)
    this.lifecycleOperation = active
    try {
      return await active
    } finally {
      this.lifecycleOperation = null
    }
  }

  public async settleLifecycle(): Promise<void> {
    await this.lifecycleOperation?.catch(() => undefined)
  }

  public async authorizeNativeRestore(
    input: NativeRestoreRequest,
    sessionCookie?: string,
  ): Promise<string> {
    const port = this.currentPort
    if (this.phase !== 'ready' || !port || !(await this.probeAuthenticatedHealth(port)).verified) {
      throw new Error('The local backend could not be authenticated for restore.')
    }
    const headers: Record<string, string> = {
      'Content-Type': 'application/json',
      'X-SmartRetail-Desktop-Token': this.launchToken,
    }
    if (sessionCookie && /^[A-Za-z0-9._-]+$/.test(sessionCookie)) {
      headers.Cookie = DESKTOP_SESSION_COOKIE + '=' + sessionCookie
    }
    const response = await fetch('http://127.0.0.1:' + port + '/_internal/authorize-restore', {
      method: 'POST',
      headers,
      body: JSON.stringify(input),
      redirect: 'error',
      signal: AbortSignal.timeout(60_000),
    })
    const result: { grant?: unknown; detail?: unknown } = await response.json()
    if (!response.ok || typeof result.grant !== 'string' || !/^[0-9a-f]{64}$/.test(result.grant)) {
      const message = typeof result.detail === 'string' ? sanitizeDiagnosticText(result.detail) : ''
      throw new Error(message || 'The local backend denied restore authorization.')
    }
    return result.grant
  }

  public async start(): Promise<BackendStatusSnapshot> {
    if (this.child && this.trackedPid) {
      await this.stop()
    }

    this.stopping = false
    this.errorMessage = null
    this.databaseStatus = 'unknown'
    this.phase = 'starting'
    this.launchToken = crypto.randomBytes(32).toString('hex')
    try {
      this.jwtSecret = this.opts.jwtSecretProvider
        ? this.opts.jwtSecretProvider(this.activeEnvironment)
        : this.jwtSecret || crypto.randomBytes(32).toString('hex')
    } catch (err) {
      this.phase = 'error'
      this.errorMessage = sanitizeDiagnosticText(
        err instanceof Error ? err.message : 'Secure signing secret unavailable.',
      )
      this.pushLog(this.errorMessage)
      this.emitStatus()
      return this.getStatusSnapshot()
    }
    this.emitStatus()

    const maxAttempts = 3
    for (let attempt = 1; attempt <= maxAttempts; attempt += 1) {
      const port = await findFreeLoopbackPort()
      this.currentPort = port
      const started = await this.launchAndWaitOnPort(port)
      if (started.ok) {
        return this.getStatusSnapshot()
      }
      if (!started.portConflict || attempt === maxAttempts) {
        if ((this.phase as BackendLifecyclePhase) !== 'crashed') {
          this.phase = 'error'
        }
        this.errorMessage = started.reason || 'Local backend failed to start.'
        this.emitStatus()
        return this.getStatusSnapshot()
      }
      this.pushLog(`Port ${port} conflict detected on attempt ${attempt}; retrying fresh port.`)
    }

    return this.getStatusSnapshot()
  }

  private async launchAndWaitOnPort(
    port: number,
  ): Promise<{ ok: boolean; portConflict: boolean; reason?: string }> {
    const isWin = process.platform === 'win32'
    let command: string
    let args: string[]
    let cwd: string

    if (this.opts.isPackaged) {
      command = this.opts.backendDirOrExe
      if (!fs.existsSync(command)) {
        return { ok: false, portConflict: false, reason: 'Packaged backend executable is missing.' }
      }
      args = ['--host', '127.0.0.1', '--port', String(port)]
      cwd = path.dirname(command)
    } else {
      const backendRoot = path.resolve(this.opts.backendDirOrExe)
      const venvPython = isWin
        ? path.join(backendRoot, '.venv', 'Scripts', 'python.exe')
        : path.join(backendRoot, '.venv', 'bin', 'python')
      if (!fs.existsSync(venvPython)) {
        return {
          ok: false,
          portConflict: false,
          reason: `Backend virtual environment Python not found at ${venvPython}`,
        }
      }
      command = venvPython
      args = ['desktop_entry.py', '--host', '127.0.0.1', '--port', String(port)]
      cwd = backendRoot
    }

    const childEnv: NodeJS.ProcessEnv = {
      ...process.env,
      APP_ENV: this.opts.isPackaged ? 'production' : 'development',
      SMARTRETAIL_DESKTOP_MODE: '1',
      SMARTRETAIL_DESKTOP_TOKEN: this.launchToken,
      SMARTRETAIL_DATA_DIR: this.opts.dataDir,
      SMARTRETAIL_ACTIVE_ENV: this.activeEnvironment,
      SMARTRETAIL_ALLOW_LOCAL_RECOVERY: '1',
      JWT_SECRET_KEY: this.jwtSecret,
      CORS_ORIGINS: this.opts.allowedUiOrigin,
      COOKIE_NAME: DESKTOP_SESSION_COOKIE,
      COOKIE_SECURE: 'false',
      COOKIE_SAMESITE: 'lax',
      PYTHONUNBUFFERED: '1',
    }

    const inDemo = this.activeEnvironment === 'demo'
    if (this.opts.isPackaged || inDemo) {
      childEnv.SMARTRETAIL_IGNORE_DOTENV = '1'
    }
    const databaseUrl = this.opts.databaseUrl?.trim()
    if (!inDemo && databaseUrl) {
      childEnv.DATABASE_URL = databaseUrl
    } else {
      delete childEnv.DATABASE_URL
    }

    let exitedEarly = false
    let sawPortConflict = false

    const proc = spawn(command, args, {
      cwd,
      env: childEnv,
      shell: false,
      windowsHide: true,
      stdio: ['ignore', 'pipe', 'pipe'],
    })

    this.child = proc
    this.trackedPid = proc.pid ?? null

    proc.stdout?.on('data', (chunk: Buffer) => {
      for (const line of chunk.toString('utf-8').split(/\r?\n/)) {
        if (line.trim()) this.pushLog(line)
      }
    })

    proc.stderr?.on('data', (chunk: Buffer) => {
      const text = chunk.toString('utf-8')
      if (/address already in use|Errno 10048|EADDRINUSE/i.test(text)) {
        sawPortConflict = true
      }
      for (const line of text.split(/\r?\n/)) {
        if (line.trim()) this.pushLog(line)
      }
    })

    proc.on('exit', (code, signal) => {
      exitedEarly = true
      const expectedStop = this.stopping
      this.child = null
      this.trackedPid = null
      if (!expectedStop) {
        this.phase = 'crashed'
        this.errorMessage = `Local backend exited unexpectedly (code=${code ?? 'null'}, signal=${signal ?? 'null'}).`
        this.pushLog(this.errorMessage)
        this.emitStatus()
      }
    })

    const deadline = Date.now() + (this.opts.startupTimeoutMs ?? 30000)
    while (Date.now() < deadline) {
      if (exitedEarly) {
        return {
          ok: false,
          portConflict: sawPortConflict,
          reason: sawPortConflict
            ? 'Port conflict while starting local backend.'
            : 'Local backend process terminated during startup.',
        }
      }

      const check = await this.probeAuthenticatedHealth(port)
      if (check.verified) {
        this.databaseStatus = check.payload.database
        this.phase = check.payload.database === 'unconfigured' ? 'unconfigured' : 'ready'
        this.emitStatus()
        return { ok: true, portConflict: false }
      }
      await new Promise((r) => setTimeout(r, 250))
    }

    await this.stop()
    return { ok: false, portConflict: false, reason: 'Timed out waiting for local backend readiness.' }
  }

  private async probeAuthenticatedHealth(
    port: number,
  ): Promise<{ verified: boolean; payload: BackendHealthPayload }> {
    const nonce = crypto.randomBytes(16).toString('hex')
    return new Promise((resolve) => {
      const req = http.get(
        `http://127.0.0.1:${port}/health?nonce=${nonce}`,
        { timeout: 1500 },
        (res) => {
          let body = ''
          res.setEncoding('utf-8')
          res.on('data', (d) => {
            body += d
          })
          res.on('end', () => {
            if (res.statusCode !== 200) {
              resolve({ verified: false, payload: { status: 'error', database: 'unreachable' } })
              return
            }
            const proofHeader = res.headers['x-smartretail-desktop-proof']
            const proof = Array.isArray(proofHeader) ? proofHeader[0] : proofHeader
            if (!verifyHealthChallengeProof(this.launchToken, nonce, proof)) {
              this.pushLog('Rejected unverified /health responder lacking desktop launch proof.')
              resolve({ verified: false, payload: { status: 'error', database: 'unreachable' } })
              return
            }
            try {
              const parsed = JSON.parse(body) as BackendHealthPayload
              resolve({ verified: true, payload: parsed })
            } catch {
              resolve({ verified: false, payload: { status: 'error', database: 'unreachable' } })
            }
          })
        },
      )
      req.on('error', () =>
        resolve({ verified: false, payload: { status: 'starting', database: 'unreachable' } }),
      )
      req.on('timeout', () => {
        req.destroy()
        resolve({ verified: false, payload: { status: 'starting', database: 'unreachable' } })
      })
    })
  }

  public async runMaintenanceCli(
    cliArgs: string[], restoreGrant?: string,
  ): Promise<{ ok: boolean; exitCode: number | null; stdout: string; stderr: string }> {
    const isWin = process.platform === 'win32'
    let command: string
    let args: string[]
    let cwd: string

    if (this.opts.isPackaged) {
      command = this.opts.backendDirOrExe
      if (!fs.existsSync(command)) {
        return {
          ok: false,
          exitCode: 1,
          stdout: '',
          stderr: 'Packaged backend executable is missing.',
        }
      }
      args = [...cliArgs]
      cwd = path.dirname(command)
    } else {
      const backendRoot = path.resolve(this.opts.backendDirOrExe)
      const venvPython = isWin
        ? path.join(backendRoot, '.venv', 'Scripts', 'python.exe')
        : path.join(backendRoot, '.venv', 'bin', 'python')
      if (!fs.existsSync(venvPython)) {
        return {
          ok: false,
          exitCode: 1,
          stdout: '',
          stderr: `Backend virtual environment Python not found at ${venvPython}`,
        }
      }
      command = venvPython
      args = ['desktop_entry.py', ...cliArgs]
      cwd = backendRoot
    }

    const childEnv: NodeJS.ProcessEnv = {
      ...process.env,
      APP_ENV: this.opts.isPackaged ? 'production' : 'development',
      SMARTRETAIL_DESKTOP_MODE: '1',
      SMARTRETAIL_DATA_DIR: this.opts.dataDir,
      SMARTRETAIL_ACTIVE_ENV: this.activeEnvironment,
      PYTHONUNBUFFERED: '1',
    }
    childEnv.SMARTRETAIL_IGNORE_DOTENV = '1'
    delete childEnv.DATABASE_URL
    delete childEnv.SMARTRETAIL_RESTORE_GRANT
    if (restoreGrant) {
      childEnv.SMARTRETAIL_RESTORE_GRANT = restoreGrant
      childEnv.SMARTRETAIL_DESKTOP_TOKEN = this.launchToken
    }

    return new Promise((resolve) => {
      const proc = spawn(command, args, {
        cwd,
        env: childEnv,
        shell: false,
        windowsHide: true,
        stdio: ['ignore', 'pipe', 'pipe'],
      })
      let stdout = ''
      let stderr = ''
      const timer = setTimeout(() => {
        try {
          proc.kill()
        } catch {
          // ignore
        }
      }, 60000)

      proc.stdout?.on('data', (d: Buffer) => {
        stdout += d.toString('utf-8')
      })
      proc.stderr?.on('data', (d: Buffer) => {
        stderr += d.toString('utf-8')
      })
      proc.on('error', () => {
        clearTimeout(timer)
        resolve({ ok: false, exitCode: null, stdout: '', stderr: 'Unable to start local maintenance.' })
      })
      proc.on('close', (code) => {
        clearTimeout(timer)
        resolve({
          ok: code === 0,
          exitCode: code,
          stdout: stdout.trim(),
          stderr: sanitizeDiagnosticText(stderr.trim()),
        })
      })
    })
  }

  public async stop({ graceful = false } = {}): Promise<void> {
    const child = this.child
    const pid = this.trackedPid
    const port = this.currentPort
    if (!child || !pid) {
      if (graceful) throw new Error('The local backend is no longer running. Restart SmartRetail before trying restore again.')
      this.phase = 'stopped'
      return
    }

    this.stopping = true
    const started = Date.now()

    const accepted = port === null ? false : await new Promise<boolean>((resolve) => {
        const req = http.request(
          {
            hostname: '127.0.0.1',
            port,
            path: '/_internal/shutdown',
            method: 'POST',
            timeout: 3500,
            headers: {
              'X-SmartRetail-Desktop-Token': this.launchToken,
              'Content-Length': '0',
            },
          },
          (response) => {
            response.resume()
            resolve(response.statusCode === 200)
          },
        )
        req.on('error', () => resolve(false))
        req.on('timeout', () => {
          req.destroy()
          resolve(false)
        })
        req.end()
    })
    if (graceful && !accepted) {
      this.stopping = false
      this.pushLog('Backend did not acknowledge the graceful shutdown request.')
      throw new Error('The backend could not begin a graceful shutdown. Restart SmartRetail before trying restore again.')
    }

    const outcome = await new Promise<'clean' | 'failed' | 'timeout'>((resolve) => {
      if (child.exitCode !== null || child.signalCode !== null) {
        resolve(child.exitCode === 0 ? 'clean' : 'failed')
        return
      }
      const onExit = (code: number | null) => {
        clearTimeout(timer)
        resolve(code === 0 ? 'clean' : 'failed')
      }
      const timer = setTimeout(() => {
        child.removeListener('exit', onExit)
        resolve('timeout')
      }, graceful ? 20_000 : 8_000)
      child.once('exit', onExit)
    })

    this.pushLog('Backend shutdown ' + outcome + ' after ' + (Date.now() - started) + ' ms.')
    if (outcome !== 'clean' && graceful) {
      this.stopping = false
      if (outcome === 'timeout') {
        throw new Error('The backend is still closing active requests. Restart SmartRetail before trying restore again.')
      }
      this.phase = 'crashed'
      this.errorMessage = 'The backend stopped unexpectedly. Restart SmartRetail before trying restore again.'
      this.emitStatus()
      throw new Error(this.errorMessage)
    }

    // Fallback strictly to the tracked PID tree for ordinary application shutdown.
    if (outcome === 'timeout' && this.trackedPid === pid) {
      if (process.platform === 'win32') {
        spawnSync('taskkill', ['/PID', String(pid), '/T', '/F'], {
          shell: false,
          windowsHide: true,
        })
      } else {
        try {
          process.kill(pid, 'SIGKILL')
        } catch {
          // Process already exited
        }
      }
    }

    this.child = null
    this.trackedPid = null
    this.phase = 'stopped'
    this.emitStatus()
  }
}

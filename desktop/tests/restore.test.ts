import * as fs from 'node:fs'
import * as os from 'node:os'
import * as path from 'node:path'
import type { BrowserWindow, IpcMainInvokeEvent } from 'electron'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const electron = vi.hoisted(() => ({
  callbacks: new Map<string, (event: IpcMainInvokeEvent, args?: unknown) => unknown>(),
  cookies: vi.fn(),
  clear: vi.fn(),
  clipboardValue: '',
  writeText: vi.fn(async (value: string) => {
    electron.clipboardValue = value
  }),
  readText: vi.fn(async () => electron.clipboardValue),
}))
vi.mock('electron', () => ({
  app: { isPackaged: true, getVersion: () => '0.2.2' },
  BrowserWindow: class {},
  clipboard: {
    writeText: electron.writeText,
    readText: electron.readText,
  },
  dialog: {},
  ipcMain: {
    handle: (channel: string, handler: (event: IpcMainInvokeEvent, args?: unknown) => unknown) =>
      electron.callbacks.set(channel, handler),
    removeHandler: (channel: string) => electron.callbacks.delete(channel),
  },
  session: { fromPartition: () => ({ cookies: { get: electron.cookies }, clearStorageData: electron.clear }) },
}))

import { resolveDesktopAppPaths } from '../src/app-paths'
import { BackendManager, type BackendStatusSnapshot } from '../src/backend-manager'
import { registerDesktopIpcHandlers } from '../src/ipc-handlers'

const appOrigin = 'http://127.0.0.1:12340'
const apiOrigin = 'http://127.0.0.1:12341'
const status: BackendStatusSnapshot = {
  phase: 'ready', activeEnvironment: 'production', databaseStatus: 'connected',
  apiOrigin, port: 12341, logs: [], errorMessage: null,
}
const payload = { source: 'internal', filename: 'manual.db', confirmPhrase: 'RESTORE' }
let root: string
let sender: IpcMainInvokeEvent
let manager: BackendManager

function restore(event = sender, data: unknown = payload) {
  const handler = electron.callbacks.get('desktop:restoreBackupExclusive')
  if (!handler) throw new Error('Restore IPC handler missing')
  return handler(event, data)
}

beforeEach(() => {
  vi.clearAllMocks()
  root = fs.mkdtempSync(path.join(os.tmpdir(), 'smartretail-ipc-test-'))
  const paths = resolveDesktopAppPaths({ isPackaged: true, explicitRoot: root })
  fs.writeFileSync(path.join(paths.backups, 'manual.db'), 'selected synthetic fixture')
  manager = new BackendManager({
    isPackaged: true, backendDirOrExe: 'test', dataDir: root,
    logFilePath: path.join(paths.logs, 'test.log'), allowedUiOrigin: appOrigin,
  })
  vi.spyOn(manager, 'getApiOrigin').mockReturnValue(apiOrigin)
  vi.spyOn(manager, 'getStatusSnapshot').mockReturnValue(status)
  vi.spyOn(manager, 'stop').mockResolvedValue(undefined)
  vi.spyOn(manager, 'start').mockResolvedValue(status)
  vi.spyOn(manager, 'runMaintenanceCli').mockResolvedValue({
    ok: true, exitCode: 0, stdout: '{"restored":true}', stderr: '',
  })
  electron.cookies.mockResolvedValue([{ httpOnly: true, value: 'controlled-test-cookie' }])
  electron.clear.mockResolvedValue(undefined)
  const webContents = {}
  const window = { isDestroyed: () => false, webContents } as BrowserWindow
  sender = { sender: webContents, senderFrame: { url: appOrigin, parent: null } } as IpcMainInvokeEvent
  registerDesktopIpcHandlers({
    getMainWindow: () => window, expectedUiOrigin: appOrigin, backendManager: manager, appPaths: paths,
  })
})

afterEach(() => {
  fs.rmSync(root, { recursive: true, force: true })
})

describe('Native restore IPC authorization and lifecycle', () => {
  it('passes only the Main-owned cookie and backend permit, then restarts after a graceful stop', async () => {
    const authorize = vi.spyOn(manager, 'authorizeNativeRestore').mockResolvedValue('trusted-backend-permit')
    await expect(restore()).resolves.toMatchObject({ ok: true })
    expect(authorize).toHaveBeenCalledWith(expect.objectContaining({ confirmationText: 'RESTORE' }), 'controlled-test-cookie')
    expect(manager.stop).toHaveBeenCalledWith({ graceful: true })
    expect(manager.runMaintenanceCli).toHaveBeenCalledWith(
      ['--restore-file', fs.realpathSync(path.join(root, 'backups', 'manual.db'))],
      'trusted-backend-permit',
    )
    expect(electron.clear).toHaveBeenCalledWith({ storages: ['cookies'] })
    expect(vi.mocked(authorize).mock.invocationCallOrder[0]).toBeLessThan(vi.mocked(manager.stop).mock.invocationCallOrder[0])
  })

  it.each(['sign-in required', 'administrator role required', 'session expired'])(
    'keeps the runtime and files active when authorization says %s',
    async (reason) => {
      vi.spyOn(manager, 'authorizeNativeRestore').mockRejectedValue(new Error(reason))
      await expect(restore(sender, { ...payload, role: 'admin' })).resolves.toMatchObject({ ok: false, error: reason })
      expect(manager.stop).not.toHaveBeenCalled()
      expect(manager.runMaintenanceCli).not.toHaveBeenCalled()
      expect(electron.clear).not.toHaveBeenCalled()
    },
  )

  it('rejects another frame or missing confirmation before authorization', async () => {
    const auth = vi.spyOn(manager, 'authorizeNativeRestore')
    const frame = { url: appOrigin, parent: {} } as IpcMainInvokeEvent['senderFrame']
    await expect(restore({ ...sender, senderFrame: frame })).rejects.toThrow()
    await expect(restore(sender, { ...payload, confirmPhrase: '' })).rejects.toThrow()
    expect(auth).not.toHaveBeenCalled()
  })

  it('leaves the maintenance CLI untouched when the backend cannot stop gracefully', async () => {
    vi.spyOn(manager, 'authorizeNativeRestore').mockResolvedValue('trusted-backend-permit')
    vi.mocked(manager.stop).mockRejectedValue(new Error('still closing requests'))
    await expect(restore()).resolves.toMatchObject({ ok: false, error: 'still closing requests' })
    expect(manager.runMaintenanceCli).not.toHaveBeenCalled()
    expect(manager.start).not.toHaveBeenCalled()
  })

  it('serializes native restore with environment switches and reopens the gate afterwards', async () => {
    let approve: (grant: string) => void = () => {}
    vi.spyOn(manager, 'authorizeNativeRestore').mockImplementation(() => new Promise((resolve) => { approve = resolve }))
    const active = restore()
    await vi.waitFor(() => expect(manager.authorizeNativeRestore).toHaveBeenCalledTimes(1))
    const switchWorkspace = electron.callbacks.get('desktop:switchEnvironment')
    if (!switchWorkspace) throw new Error('Switch IPC handler missing')
    await expect(switchWorkspace(sender, { environment: 'demo' })).rejects.toThrow(/already in progress/)
    approve('trusted-backend-permit')
    await expect(active).resolves.toMatchObject({ ok: true })
    await expect(switchWorkspace(sender, { environment: 'demo' })).resolves.toBeDefined()
    expect(manager.getActiveEnvironment()).toBe('demo')
  })

  it('copies recovery text only from trusted main frame via desktop:copyText IPC (BUG-001)', async () => {
    const copyHandler = electron.callbacks.get('desktop:copyText')
    if (!copyHandler) throw new Error('Copy IPC handler missing')
    const sampleCode = 'SR-TEST-1111-2222-3333'
    await expect(copyHandler(sender, { text: sampleCode })).resolves.toEqual({ ok: true })
    expect(electron.writeText).toHaveBeenCalledWith(sampleCode)

    const evilFrame = { url: 'https://evil.example/' } as IpcMainInvokeEvent['senderFrame']
    await expect(copyHandler({ ...sender, senderFrame: evilFrame }, { text: sampleCode })).rejects.toThrow(/blocked|untrusted/i)
    await expect(copyHandler(sender, { text: '' })).rejects.toThrow()
  })
})

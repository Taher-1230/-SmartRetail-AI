import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import {
  AlertTriangle,
  ArrowRightLeft,
  Database,
  Loader2,
  RefreshCw,
  ServerCrash,
  ShieldCheck,
  Store,
} from 'lucide-react'
import { RecoveryScreen } from '@/components/desktop/RecoveryScreen'
import { SetupWizardScreen } from '@/components/desktop/SetupWizardScreen'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import {
  desktopBridge,
  isDesktopRuntime,
  type DesktopActiveEnvironment,
  type DesktopBackendStatus,
  type DesktopRuntimeInfo,
} from '@/runtime/desktopBridge'
import { DesktopEnvironmentContext } from '@/runtime/desktopEnvironmentContext'
import { setRuntimeApiBaseUrl } from '@/services/apiClient'
import { setupService } from '@/services/setupService'
import type { SystemStatus } from '@/types'

const SWITCH_TIMEOUT_MS = 40000

async function withTimeout<T>(promise: Promise<T>, timeoutMs: number, timeoutMessage: string): Promise<T> {
  let timer: ReturnType<typeof setTimeout> | undefined
  try {
    return await Promise.race([
      promise,
      new Promise<never>((_resolve, reject) => {
        timer = setTimeout(() => reject(new Error(timeoutMessage)), timeoutMs)
      }),
    ])
  } finally {
    if (timer !== undefined) clearTimeout(timer)
  }
}

export function DesktopGate({ children }: { children: ReactNode }) {
  const isDesktop = isDesktopRuntime()
  const [runtimeInfo, setRuntimeInfo] = useState<DesktopRuntimeInfo | null>(null)
  const [status, setStatus] = useState<DesktopBackendStatus | null>(null)
  const [systemStatus, setSystemStatus] = useState<SystemStatus | null>(null)
  const [systemError, setSystemError] = useState<string | null>(null)
  const [loading, setLoading] = useState(isDesktop)
  const [checkingSystem, setCheckingSystem] = useState(false)
  const [switchingTarget, setSwitchingTarget] = useState<DesktopActiveEnvironment | null>(null)
  const [retrying, setRetrying] = useState(false)
  const [appEpoch, setAppEpoch] = useState(0)

  const initialApiOriginRef = useRef<string | null>(null)
  const switchingRef = useRef(false)

  const refreshSystemStatus = useCallback(async (): Promise<SystemStatus | null> => {
    setCheckingSystem(true)
    setSystemError(null)
    try {
      const sys = await setupService.getSystemStatus()
      setSystemStatus(sys)
      return sys
    } catch (err) {
      const msg =
        err instanceof Error && err.message
          ? err.message
          : 'Unable to query local SmartRetail backend system status.'
      setSystemStatus(null)
      setSystemError(msg)
      return null
    } finally {
      setCheckingSystem(false)
    }
  }, [])

  useEffect(() => {
    if (!isDesktop) return
    let active = true

    const unsub = desktopBridge.subscribeBackendStatus((nextStatus) => {
      if (!active) return
      setStatus(nextStatus)
      if (nextStatus.apiOrigin) {
        setRuntimeApiBaseUrl(nextStatus.apiOrigin)
      }
      // Avoid racing CSP/fetch against the old document while an environment switch/reload is in flight
      if (nextStatus.phase === 'ready' && !switchingRef.current) {
        void refreshSystemStatus()
      }
    })

    desktopBridge
      .getRuntimeInfo()
      .then(async (info) => {
        if (!active || !info) return
        setRuntimeInfo(info)
        setStatus(info.backendStatus)
        if (info.backendStatus.apiOrigin) {
          if (initialApiOriginRef.current === null) {
            initialApiOriginRef.current = info.backendStatus.apiOrigin
          }
          setRuntimeApiBaseUrl(info.backendStatus.apiOrigin)
        }
        if (info.backendStatus.phase === 'ready') {
          await refreshSystemStatus()
        }
      })
      .catch((err) => {
        if (!active) return
        setSystemError(
          err instanceof Error ? err.message : 'Failed to initialize desktop runtime bridge.',
        )
      })
      .finally(() => {
        if (active) setLoading(false)
      })

    return () => {
      active = false
      unsub()
    }
  }, [isDesktop, refreshSystemStatus])

  const remountApplicationState = useCallback(async () => {
    const info = await desktopBridge.getRuntimeInfo()
    if (info) {
      setRuntimeInfo(info)
      setStatus(info.backendStatus)
      const nextOrigin = info.backendStatus.apiOrigin
      if (nextOrigin) {
        setRuntimeApiBaseUrl(nextOrigin)
      }
      // Reload Electron window whenever the backend port changed (updates document CSP connect-src & Router)
      if (
        nextOrigin &&
        initialApiOriginRef.current &&
        nextOrigin !== initialApiOriginRef.current &&
        window.smartretailDesktop?.reloadWindow
      ) {
        const reloaded = await desktopBridge.reloadWindow()
        if (reloaded) return
      }
    }
    await refreshSystemStatus()
    setAppEpoch((prev) => prev + 1)
  }, [refreshSystemStatus])

  const switchEnvironment = useCallback(
    async (target: DesktopActiveEnvironment) => {
      if (switchingRef.current) return
      switchingRef.current = true
      setSwitchingTarget(target)
      setSystemError(null)
      try {
        const next = await withTimeout(
          desktopBridge.switchEnvironment(target),
          SWITCH_TIMEOUT_MS,
          `Timed out waiting for ${target === 'demo' ? 'Demo Mode' : 'Real Store Mode'} backend startup.`,
        )
        if (!next) {
          throw new Error('Desktop environment switching is unavailable.')
        }
        setStatus(next)
        if (next.phase !== 'ready' || !next.apiOrigin) {
          throw new Error(
            next.errorMessage ||
              `Local backend failed to become ready in ${target} mode (state: ${next.phase}).`,
          )
        }
        setRuntimeApiBaseUrl(next.apiOrigin)

        if (window.smartretailDesktop?.reloadWindow) {
          const reloaded = await desktopBridge.reloadWindow()
          if (reloaded) return
        }
        await refreshSystemStatus()
        setAppEpoch((prev) => prev + 1)
      } catch (err) {
        const msg =
          err instanceof Error && err.message
            ? err.message
            : `Failed to switch to ${target === 'demo' ? 'Demo Mode' : 'Real Store Mode'}.`
        setSystemError(msg)
        throw err instanceof Error ? err : new Error(msg)
      } finally {
        switchingRef.current = false
        setSwitchingTarget(null)
      }
    },
    [refreshSystemStatus],
  )

  const activeEnvironment: DesktopActiveEnvironment =
    systemStatus?.activeEnvironment ??
    status?.activeEnvironment ??
    runtimeInfo?.activeEnvironment ??
    'production'

  const contextValue = useMemo(
    () => ({
      isDesktop,
      activeEnvironment,
      systemStatus,
      refreshSystemStatus,
      switchEnvironment,
      remountApplicationState,
    }),
    [
      isDesktop,
      activeEnvironment,
      systemStatus,
      refreshSystemStatus,
      switchEnvironment,
      remountApplicationState,
    ],
  )

  if (!isDesktop) {
    return (
      <DesktopEnvironmentContext.Provider value={contextValue}>
        {children}
      </DesktopEnvironmentContext.Provider>
    )
  }

  const handleRetry = async () => {
    setRetrying(true)
    setSystemError(null)
    switchingRef.current = true
    try {
      const next = await withTimeout(
        desktopBridge.restartBackend(),
        SWITCH_TIMEOUT_MS,
        'Timed out restarting local retail backend.',
      )
      if (next) {
        setStatus(next)
        if (next.phase === 'ready' && next.apiOrigin) {
          setRuntimeApiBaseUrl(next.apiOrigin)
          if (window.smartretailDesktop?.reloadWindow) {
            const reloaded = await desktopBridge.reloadWindow()
            if (reloaded) return
          }
        }
      }
      await refreshSystemStatus()
    } catch (err) {
      setSystemError(err instanceof Error ? err.message : 'Backend restart failed.')
    } finally {
      switchingRef.current = false
      setRetrying(false)
    }
  }

  if (switchingTarget !== null) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#0F172A] p-6 text-slate-100">
        <Card className="w-full max-w-md border-slate-800 bg-slate-900 text-slate-100 shadow-2xl">
          <CardHeader className="text-center">
            <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-xl bg-[#059669] text-white">
              <Store className="h-6 w-6" />
            </div>
            <CardTitle className="text-xl text-white">
              {switchingTarget === 'demo'
                ? 'Launching Isolated Demo Mode'
                : 'Switching to Real Store Mode'}
            </CardTitle>
            <CardDescription className="text-slate-400">
              {switchingTarget === 'demo'
                ? 'Initializing sample SQLite database & preparing demo store workspace...'
                : 'Restarting local engine with your private production database...'}
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col items-center gap-3 pt-2">
            <Loader2 className="h-6 w-6 animate-spin text-[#059669]" />
            <div className="flex items-center gap-1.5 text-xs text-slate-400">
              <ShieldCheck className="h-3.5 w-3.5 text-[#059669]" />
              Production &amp; demo databases remain strictly isolated
            </div>
          </CardContent>
        </Card>
      </div>
    )
  }

  if (
    loading ||
    !status ||
    status.phase === 'idle' ||
    status.phase === 'starting' ||
    (status.phase === 'ready' && !systemStatus && checkingSystem)
  ) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#0F172A] p-6 text-slate-100">
        <Card className="w-full max-w-md border-slate-800 bg-slate-900 text-slate-100 shadow-2xl">
          <CardHeader className="text-center">
            <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-xl bg-[#059669] text-white">
              <Store className="h-6 w-6" />
            </div>
            <CardTitle className="text-xl text-white">SmartRetail</CardTitle>
            <CardDescription className="text-slate-400">
              Starting local FastAPI &amp; SQLite retail engine...
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col items-center gap-3 pt-2">
            <Loader2 className="h-6 w-6 animate-spin text-[#059669]" />
            <div className="flex items-center gap-1.5 text-xs text-slate-400">
              <ShieldCheck className="h-3.5 w-3.5 text-[#059669]" />
              Loopback-only local communication active
            </div>
          </CardContent>
        </Card>
      </div>
    )
  }

  if (status.phase === 'unconfigured') {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#F8FAFC] p-6">
        <Card className="w-full max-w-xl border-amber-200 shadow-lg">
          <CardHeader>
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-amber-100 text-amber-800">
                <Database className="h-5 w-5" />
              </div>
              <div>
                <CardTitle>Database Setup Required</CardTitle>
                <CardDescription>
                  SmartRetail Desktop ({runtimeInfo?.appVersion ?? '0.2.1'})
                </CardDescription>
              </div>
            </div>
          </CardHeader>
          <CardContent className="space-y-4 text-xs leading-relaxed text-slate-700">
            <p className="rounded-md border border-amber-200 bg-amber-50 p-3 text-amber-900">
              No database override or SQLite path was configured for this session.
            </p>
            {runtimeInfo && (
              <div className="space-y-1 rounded-md border border-slate-200 bg-slate-50 p-3">
                <p className="font-semibold text-slate-900">
                  Application Data Directory ({runtimeInfo.dataDirectories.bucket}):
                </p>
                <p className="break-all font-mono text-[11px] text-slate-600">
                  {runtimeInfo.dataDirectories.root}
                </p>
              </div>
            )}
            <div className="flex justify-end">
              <Button onClick={() => void handleRetry()} disabled={retrying}>
                {retrying ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <RefreshCw className="h-4 w-4" />
                )}
                Re-check Backend &amp; Database
              </Button>
            </div>
          </CardContent>
        </Card>
      </div>
    )
  }

  if (status.phase === 'crashed' || status.phase === 'error' || systemError) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#F8FAFC] p-6">
        <Card className="w-full max-w-2xl border-red-200 shadow-lg">
          <CardHeader>
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-red-100 text-red-700">
                <ServerCrash className="h-5 w-5" />
              </div>
              <div>
                <CardTitle>Local Retail Engine Interrupted</CardTitle>
                <CardDescription>
                  {systemError ||
                    status.errorMessage ||
                    'The local FastAPI service is not responding.'}
                </CardDescription>
              </div>
            </div>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="rounded-md border border-slate-200 bg-slate-950 p-3 text-[11px] text-slate-200">
              <p className="mb-1.5 flex items-center gap-1.5 font-semibold text-slate-300">
                <AlertTriangle className="h-3.5 w-3.5 text-amber-400" />
                Sanitized Backend Diagnostics
              </p>
              <pre className="max-h-48 overflow-y-auto whitespace-pre-wrap font-mono">
                {status.logs.length > 0 ? status.logs.join('\n') : 'No diagnostic log lines captured.'}
              </pre>
            </div>
            <div className="flex flex-wrap items-center justify-between gap-2">
              {activeEnvironment === 'demo' && (
                <Button
                  type="button"
                  variant="outline"
                  disabled={retrying}
                  onClick={() => void switchEnvironment('production').catch(() => undefined)}
                >
                  <ArrowRightLeft className="h-4 w-4" />
                  Switch to Real Store Mode
                </Button>
              )}
              <div className="ml-auto flex flex-wrap gap-2">
                {status.phase === 'ready' && (
                  <Button
                    type="button"
                    variant="outline"
                    disabled={checkingSystem || retrying}
                    onClick={() => void refreshSystemStatus()}
                  >
                    {checkingSystem ? (
                      <Loader2 className="h-4 w-4 animate-spin" />
                    ) : (
                      <RefreshCw className="h-4 w-4" />
                    )}
                    Retry Connection
                  </Button>
                )}
                <Button onClick={() => void handleRetry()} disabled={retrying}>
                  {retrying ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    <RefreshCw className="h-4 w-4" />
                  )}
                  Restart Local Backend
                </Button>
              </div>
            </div>
          </CardContent>
        </Card>
      </div>
    )
  }

  if (systemStatus?.databaseStatus === 'recovery_required') {
    return (
      <DesktopEnvironmentContext.Provider value={contextValue}>
        <RecoveryScreen
          systemStatus={systemStatus}
          onRecovered={remountApplicationState}
          onSwitchToDemo={() => switchEnvironment('demo')}
        />
      </DesktopEnvironmentContext.Provider>
    )
  }

  if (systemStatus?.databaseStatus === 'needs_setup') {
    return (
      <DesktopEnvironmentContext.Provider value={contextValue}>
        <SetupWizardScreen
          onComplete={remountApplicationState}
          onSwitchToDemo={() => switchEnvironment('demo')}
        />
      </DesktopEnvironmentContext.Provider>
    )
  }

  return (
    <DesktopEnvironmentContext.Provider value={contextValue}>
      <div key={`${activeEnvironment}-${appEpoch}`} className="contents">
        {children}
      </div>
    </DesktopEnvironmentContext.Provider>
  )
}

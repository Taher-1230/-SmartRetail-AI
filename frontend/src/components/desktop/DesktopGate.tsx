import { useEffect, useState, type ReactNode } from 'react'
import { AlertTriangle, Database, Loader2, RefreshCw, ServerCrash, ShieldCheck, Store } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import {
  desktopBridge,
  isDesktopRuntime,
  type DesktopBackendStatus,
  type DesktopRuntimeInfo,
} from '@/runtime/desktopBridge'
import { setRuntimeApiBaseUrl } from '@/services/apiClient'

export function DesktopGate({ children }: { children: ReactNode }) {
  const isDesktop = isDesktopRuntime()
  const [runtimeInfo, setRuntimeInfo] = useState<DesktopRuntimeInfo | null>(null)
  const [status, setStatus] = useState<DesktopBackendStatus | null>(null)
  const [loading, setLoading] = useState(isDesktop)
  const [retrying, setRetrying] = useState(false)

  useEffect(() => {
    if (!isDesktop) return
    let active = true

    const unsub = desktopBridge.subscribeBackendStatus((nextStatus) => {
      if (!active) return
      setStatus(nextStatus)
      if (nextStatus.apiOrigin) {
        setRuntimeApiBaseUrl(nextStatus.apiOrigin)
      }
    })

    desktopBridge
      .getRuntimeInfo()
      .then((info) => {
        if (!active || !info) return
        setRuntimeInfo(info)
        setStatus(info.backendStatus)
        if (info.backendStatus.apiOrigin) {
          setRuntimeApiBaseUrl(info.backendStatus.apiOrigin)
        }
      })
      .finally(() => {
        if (active) setLoading(false)
      })

    return () => {
      active = false
      unsub()
    }
  }, [isDesktop])

  if (!isDesktop) {
    return <>{children}</>
  }

  const handleRetry = async () => {
    setRetrying(true)
    try {
      const next = await desktopBridge.restartBackend()
      if (next) {
        setStatus(next)
        if (next.apiOrigin) setRuntimeApiBaseUrl(next.apiOrigin)
      }
    } finally {
      setRetrying(false)
    }
  }

  if (loading || !status || status.phase === 'idle' || status.phase === 'starting') {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#0F172A] p-6 text-slate-100">
        <Card className="w-full max-w-md border-slate-800 bg-slate-900 text-slate-100 shadow-2xl">
          <CardHeader className="text-center">
            <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-xl bg-[#059669] text-white">
              <Store className="h-6 w-6" />
            </div>
            <CardTitle className="text-xl text-white">SmartRetail</CardTitle>
            <CardDescription className="text-slate-400">
              Starting local FastAPI retail engine &amp; verifying security handshake...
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
                  SmartRetail Packaged Desktop Preview ({runtimeInfo?.appVersion ?? '0.1.0'})
                </CardDescription>
              </div>
            </div>
          </CardHeader>
          <CardContent className="space-y-4 text-xs leading-relaxed text-slate-700">
            <p className="rounded-md border border-amber-200 bg-amber-50 p-3 text-amber-900">
              For security, installed desktop packages do <strong>not</strong> bundle development Supabase credentials or `.env` files. Offline SQLite storage is scheduled for Day 5.
            </p>
            {runtimeInfo && (
              <div className="space-y-1 rounded-md border border-slate-200 bg-slate-50 p-3">
                <p className="font-semibold text-slate-900">
                  Application Data Directory ({runtimeInfo.dataDirectories.bucket}):
                </p>
                <p className="break-all font-mono text-[11px] text-slate-600">
                  {runtimeInfo.dataDirectories.root}
                </p>
                <p className="pt-1 text-slate-500">
                  To run this preview against an isolated PostgreSQL instance, place a `database.json` file (`{`{"databaseUrl": "..."}`}`) in the `config` folder or launch via `scripts/dev-desktop.ps1`.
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

  if (status.phase === 'crashed' || status.phase === 'error') {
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
                  {status.errorMessage || 'The local FastAPI service is not responding.'}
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
            <div className="flex justify-end">
              <Button onClick={() => void handleRetry()} disabled={retrying}>
                {retrying ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <RefreshCw className="h-4 w-4" />
                )}
                Restart Local Backend
              </Button>
            </div>
          </CardContent>
        </Card>
      </div>
    )
  }

  return <>{children}</>
}

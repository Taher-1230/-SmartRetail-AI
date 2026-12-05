import { Suspense, useState } from 'react'
import { Outlet } from 'react-router-dom'
import { AlertCircle, ArrowRightLeft, Loader2, RefreshCw, Sparkles } from 'lucide-react'
import { Sidebar } from '@/components/layout/Sidebar'
import { TopBar } from '@/components/layout/TopBar'
import { Button } from '@/components/ui/button'
import { useApp } from '@/hooks/useApp'
import { useDesktopEnvironment } from '@/runtime/desktopEnvironmentContext'

export function AppLayout() {
  const { dataError, isLoadingData, refreshAll } = useApp()
  const { isDesktop, activeEnvironment, switchEnvironment } = useDesktopEnvironment()
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false)
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)
  const [switchingEnv, setSwitchingEnv] = useState(false)

  return (
    <div className="flex min-h-screen w-full overflow-x-hidden bg-[#F8FAFC] text-slate-900">
      <Sidebar
        collapsed={sidebarCollapsed}
        onToggleCollapse={() => setSidebarCollapsed((prev) => !prev)}
        mobileOpen={mobileMenuOpen}
        onCloseMobile={() => setMobileMenuOpen(false)}
      />
      <div className="flex min-w-0 flex-1 flex-col">
        {isDesktop && activeEnvironment === 'demo' && (
          <div
            role="status"
            className="no-print flex flex-wrap items-center justify-between gap-2 border-b border-amber-300 bg-amber-100 px-4 py-2 text-xs text-amber-950 lg:px-8"
          >
            <div className="flex items-center gap-2 font-medium">
              <Sparkles className="h-3.5 w-3.5 shrink-0 text-amber-700" />
              <span>
                <strong>Demo Mode — Isolated Sample Database</strong> (changes here never affect
                your real shop database)
              </span>
            </div>
            <Button
              type="button"
              size="sm"
              variant="outline"
              disabled={switchingEnv}
              onClick={async () => {
                setSwitchingEnv(true)
                try {
                  await switchEnvironment('production')
                } catch {
                  // DesktopGate surfaces actionable switch error UI cleanly
                } finally {
                  setSwitchingEnv(false)
                }
              }}
              className="h-7 border-amber-400 bg-white text-xs text-amber-950 hover:bg-amber-50"
            >
              {switchingEnv ? (
                <Loader2 className="h-3 w-3 animate-spin" />
              ) : (
                <ArrowRightLeft className="h-3 w-3" />
              )}
              Switch to Real Store
            </Button>
          </div>
        )}
        <TopBar onOpenMobileMenu={() => setMobileMenuOpen(true)} />
        <main className="min-w-0 flex-1 p-4 sm:p-6 lg:p-8">
          <div className="mx-auto max-w-7xl space-y-5">
            {dataError && (
              <div
                role="alert"
                className="flex flex-col justify-between gap-3 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-800 sm:flex-row sm:items-center"
              >
                <div className="flex items-start gap-2.5">
                  <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-600" />
                  <div>
                    <p className="font-semibold">Backend Connection Error</p>
                    <p className="mt-0.5 text-red-700">{dataError}</p>
                  </div>
                </div>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  disabled={isLoadingData}
                  onClick={() => void refreshAll()}
                  className="shrink-0 border-red-200 bg-white text-red-700 hover:bg-red-100"
                >
                  <RefreshCw className={`h-3.5 w-3.5 ${isLoadingData ? 'animate-spin' : ''}`} />
                  Retry
                </Button>
              </div>
            )}
            <Suspense fallback={<p role="status" className="text-sm text-slate-600">Loading page…</p>}>
              <Outlet />
            </Suspense>
          </div>
        </main>
      </div>
    </div>
  )
}

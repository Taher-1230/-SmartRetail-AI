import { useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  AlertTriangle,
  Bell,
  LogOut,
  Menu,
  Search,
  Settings as SettingsIcon,
  Store,
} from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Input } from '@/components/ui/input'
import { useApp } from '@/hooks/useApp'
import { getStockStatus } from '@/utils/calculations'

interface TopBarProps {
  onOpenMobileMenu: () => void
}

export function TopBar({ onOpenMobileMenu }: TopBarProps) {
  const { products, settings, user, globalSearch, setGlobalSearch, signOut } = useApp()
  const navigate = useNavigate()
  const [notifOpen, setNotifOpen] = useState(false)
  const [profileOpen, setProfileOpen] = useState(false)
  const notifRef = useRef<HTMLDivElement>(null)
  const profileRef = useRef<HTMLDivElement>(null)

  const alertProducts = useMemo(
    () =>
      products.filter((p) => {
        const status = getStockStatus(p)
        return status === 'low_stock' || status === 'out_of_stock'
      }),
    [products],
  )

  useEffect(() => {
    const handleOutside = (event: MouseEvent) => {
      if (notifRef.current && !notifRef.current.contains(event.target as Node)) {
        setNotifOpen(false)
      }
      if (profileRef.current && !profileRef.current.contains(event.target as Node)) {
        setProfileOpen(false)
      }
    }
    document.addEventListener('mousedown', handleOutside)
    return () => document.removeEventListener('mousedown', handleOutside)
  }, [])

  const initials = (user?.name ?? 'RS')
    .split(' ')
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase())
    .join('')

  const handleSearchKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Enter' && globalSearch.trim()) {
      navigate('/products')
    }
  }

  return (
    <header className="no-print sticky top-0 z-30 flex h-16 min-w-0 items-center justify-between gap-3 border-b border-slate-200 bg-white px-4 lg:px-8">
      <div className="flex min-w-0 flex-1 items-center gap-2.5 sm:gap-3">
        <button
          type="button"
          onClick={onOpenMobileMenu}
          aria-label="Open navigation menu"
          className="shrink-0 rounded-md p-2 text-slate-600 hover:bg-slate-100 lg:hidden"
        >
          <Menu className="h-5 w-5" />
        </button>

        <div className="relative min-w-0 flex-1 max-w-md">
          <Search
            className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-slate-400"
            aria-hidden="true"
          />
          <Input
            type="search"
            value={globalSearch}
            onChange={(e) => setGlobalSearch(e.target.value)}
            onKeyDown={handleSearchKeyDown}
            placeholder="Search SKU, barcode, or product..."
            aria-label="Global catalog search"
            className="pl-9"
          />
        </div>
      </div>

      <div className="flex shrink-0 items-center gap-2 sm:gap-3">
        {/* Store info badge */}
        <div className="hidden items-center gap-2 rounded-md border border-slate-200 bg-slate-50 px-3 py-1.5 md:flex">
          {settings.logoDataUrl ? (
            <img
              src={settings.logoDataUrl}
              alt={settings.storeName}
              className="h-5 w-5 shrink-0 rounded object-contain"
            />
          ) : (
            <Store className="h-3.5 w-3.5 shrink-0 text-[#059669]" aria-hidden="true" />
          )}
          <div className="leading-tight">
            <p className="max-w-[180px] truncate text-xs font-semibold text-slate-800">
              {settings.storeName}
            </p>
            {settings.cityStatePin && (
              <p className="max-w-[180px] truncate text-[10px] text-slate-500">
                {settings.cityStatePin}
              </p>
            )}
          </div>
        </div>

        {/* Notifications popover */}
        <div className="relative" ref={notifRef}>
          <button
            type="button"
            onClick={() => setNotifOpen((prev) => !prev)}
            aria-label={`Stock alerts (${alertProducts.length})`}
            aria-expanded={notifOpen}
            className="relative flex h-9 w-9 items-center justify-center rounded-md border border-slate-200 bg-white text-slate-600 hover:bg-slate-50 hover:text-slate-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-600"
          >
            <Bell className="h-4 w-4" />
            {alertProducts.length > 0 && (
              <span className="tabular-nums absolute -top-1 -right-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-amber-600 px-1 text-[10px] font-semibold text-white">
                {alertProducts.length}
              </span>
            )}
          </button>

          {notifOpen && (
            <div className="fixed inset-x-4 top-18 z-50 rounded-lg border border-slate-200 bg-white p-3 shadow-lg sm:absolute sm:inset-x-auto sm:top-auto sm:right-0 sm:mt-2 sm:w-80">
              <div className="flex items-center justify-between border-b border-slate-100 pb-2">
                <p className="text-xs font-semibold text-slate-900">Inventory Alerts</p>
                <Badge variant={alertProducts.length > 0 ? 'warning' : 'default'}>
                  {alertProducts.length} active
                </Badge>
              </div>
              <div className="mt-2 max-h-64 space-y-1.5 overflow-y-auto">
                {alertProducts.length === 0 ? (
                  <p className="py-4 text-center text-xs text-slate-500">
                    All products are adequately stocked.
                  </p>
                ) : (
                  alertProducts.slice(0, 8).map((prod) => (
                    <button
                      key={prod.id}
                      type="button"
                      onClick={() => {
                        setNotifOpen(false)
                        navigate('/inventory')
                      }}
                      className="flex w-full items-start gap-2.5 rounded-md p-2 text-left hover:bg-slate-50"
                    >
                      <AlertTriangle
                        className={
                          prod.stockQuantity === 0
                            ? 'mt-0.5 h-4 w-4 shrink-0 text-red-600'
                            : 'mt-0.5 h-4 w-4 shrink-0 text-amber-600'
                        }
                      />
                      <div className="min-w-0 flex-1">
                        <p className="truncate text-xs font-medium text-slate-900">
                          {prod.name}
                        </p>
                        <p className="tabular-nums text-[11px] text-slate-500">
                          {prod.stockQuantity === 0
                            ? 'Out of stock'
                            : `${prod.stockQuantity} left (min ${prod.reorderThreshold})`}
                        </p>
                      </div>
                    </button>
                  ))
                )}
              </div>
              <button
                type="button"
                onClick={() => {
                  setNotifOpen(false)
                  navigate('/inventory')
                }}
                className="mt-2 w-full rounded-md border border-slate-200 py-1.5 text-center text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                Review All Inventory
              </button>
            </div>
          )}
        </div>

        {/* User profile popover */}
        <div className="relative" ref={profileRef}>
          <button
            type="button"
            onClick={() => setProfileOpen((prev) => !prev)}
            aria-expanded={profileOpen}
            aria-label="User profile menu"
            className="flex items-center gap-2 rounded-md border border-slate-200 bg-white px-2 py-1.5 text-left hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-600"
          >
            <div className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-[#0F172A] text-[11px] font-semibold text-white">
              {initials}
            </div>
            <div className="hidden leading-tight sm:block">
              <p className="text-xs font-medium text-slate-900">{user?.name}</p>
              <p className="text-[10px] capitalize text-slate-500">{user?.role}</p>
            </div>
          </button>

          {profileOpen && (
            <div className="absolute right-0 z-50 mt-2 w-56 rounded-lg border border-slate-200 bg-white p-2 shadow-lg">
              <div className="border-b border-slate-100 px-2.5 py-2">
                <p className="text-xs font-semibold text-slate-900">{user?.name}</p>
                <p className="truncate text-[11px] text-slate-500">{user?.email}</p>
                <Badge variant="secondary" className="mt-1.5 text-[10px] capitalize">
                  Role: {user?.role}
                </Badge>
              </div>
              <button
                type="button"
                onClick={() => {
                  setProfileOpen(false)
                  navigate('/settings')
                }}
                className="mt-1 flex w-full items-center gap-2 rounded-md px-2.5 py-1.5 text-xs text-slate-700 hover:bg-slate-50"
              >
                <SettingsIcon className="h-3.5 w-3.5" />
                Store Settings
              </button>
              <button
                type="button"
                onClick={async () => {
                  setProfileOpen(false)
                  await signOut()
                  navigate('/login')
                }}
                className="flex w-full items-center gap-2 rounded-md px-2.5 py-1.5 text-xs text-red-600 hover:bg-red-50"
              >
                <LogOut className="h-3.5 w-3.5" />
                Sign Out
              </button>
            </div>
          )}
        </div>
      </div>
    </header>
  )
}

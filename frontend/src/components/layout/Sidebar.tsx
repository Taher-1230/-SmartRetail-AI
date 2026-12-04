import { NavLink } from 'react-router-dom'
import {
  Banknote,
  BarChart3,
  Boxes,
  Building2,
  BookOpen,
  ChevronLeft,
  ChevronRight,
  ClipboardList,
  FileChartColumn,
  FileText,
  HardDrive,
  LineChart,
  Package,
  Receipt,
  RotateCcw,
  Settings,
  ShoppingBag,
  Store,
  UsersRound,
  X,
} from 'lucide-react'
import { useApp } from '@/hooks/useApp'
import { desktopBridge } from '@/runtime/desktopBridge'
import { cn } from '@/utils/cn'

const NAV_ITEMS = [
  { group: 'Analytics', label: 'Overview', to: '/', icon: BarChart3, adminOnly: false },
  { group: 'Sales', label: 'POS Billing', to: '/pos', icon: ShoppingBag, adminOnly: false },
  { group: 'Inventory', label: 'Products', to: '/products', icon: Package, adminOnly: false },
  { group: 'Inventory', label: 'Inventory', to: '/inventory', icon: Boxes, adminOnly: false },
  { group: 'Inventory', label: 'Suppliers', to: '/suppliers', icon: Building2, adminOnly: false },
  { group: 'Inventory', label: 'Purchases', to: '/purchases', icon: ClipboardList, adminOnly: true },
  { group: 'Sales', label: 'Transactions', to: '/transactions', icon: Receipt, adminOnly: false },
  { group: 'Sales', label: 'Returns', to: '/returns', icon: RotateCcw, adminOnly: false },
  { group: 'Sales', label: 'Quotations and Orders', to: '/orders', icon: FileText, adminOnly: false },
  { group: 'Analytics', label: 'Business Insights', to: '/business-insights', icon: LineChart, adminOnly: false },
  { group: 'Business', label: 'Customers', to: '/customers', icon: UsersRound, adminOnly: false },
  { group: 'Business', label: 'Udhaar', to: '/udhaar', icon: BookOpen, adminOnly: false },
  { group: 'Business', label: 'Expenses', to: '/expenses', icon: Receipt, adminOnly: false },
  { group: 'Business', label: 'Cash Register', to: '/cash-register', icon: Banknote, adminOnly: false },
  { group: 'Analytics', label: 'Financial Reports', to: '/financial-reports', icon: FileChartColumn, adminOnly: true },
  { group: 'System', label: 'Settings', to: '/settings', icon: Settings, adminOnly: false },
  { group: 'System', label: 'Backup and Restore', to: '/backups', icon: HardDrive, adminOnly: true },
] as const

interface SidebarProps {
  collapsed: boolean
  onToggleCollapse: () => void
  mobileOpen: boolean
  onCloseMobile: () => void
}

export function Sidebar({
  collapsed,
  onToggleCollapse,
  mobileOpen,
  onCloseMobile,
}: SidebarProps) {
  const { user } = useApp()
  const isAdmin = user?.role === 'admin'
  const groups = ['Sales', 'Inventory', 'Business', 'Analytics', 'System'] as const

  return (
    <>
      {mobileOpen && (
        <div
          className="fixed inset-0 z-40 bg-slate-950/60 lg:hidden"
          onClick={onCloseMobile}
          aria-hidden="true"
        />
      )}

      <aside
        aria-label="Primary Navigation"
        className={cn(
          'no-print fixed inset-y-0 left-0 z-50 flex shrink-0 flex-col border-r border-slate-800 bg-[#0F172A] text-slate-200 transition-all duration-200 lg:static lg:translate-x-0',
          collapsed ? 'lg:w-[72px]' : 'lg:w-60',
          mobileOpen ? 'w-64 translate-x-0' : '-translate-x-full',
        )}
      >
        {/* Brand Header */}
        <div className="flex h-16 items-center justify-between border-b border-slate-800 px-4">
          <div className="flex items-center gap-2.5 overflow-hidden">
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-[#059669] text-white">
              <Store className="h-4 w-4" aria-hidden="true" />
            </div>
            {!collapsed && (
              <div className="min-w-0">
                <p className="truncate text-sm font-semibold tracking-tight text-white">
                  SmartRetail AI
                </p>
                <p className="truncate text-[11px] text-slate-400">Retail Operations</p>
              </div>
            )}
          </div>

          <button
            type="button"
            onClick={onCloseMobile}
            aria-label="Close navigation menu"
            className="rounded-md p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white lg:hidden"
          >
            <X className="h-4 w-4" />
          </button>

          <button
            type="button"
            onClick={onToggleCollapse}
            aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            className="hidden rounded-md p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white lg:inline-flex"
          >
            {collapsed ? (
              <ChevronRight className="h-4 w-4" />
            ) : (
              <ChevronLeft className="h-4 w-4" />
            )}
          </button>
        </div>

        {/* Navigation Links */}
        <nav className="flex-1 space-y-3 overflow-y-auto px-3 py-4">
          {groups.map((group) => (
            <div key={group} role="group" aria-label={group} className="space-y-1">
              {!collapsed && <p className="px-3 text-xs font-semibold text-slate-400">{group}</p>}
              {NAV_ITEMS.filter((item) => item.group === group && (!item.adminOnly || isAdmin) && (item.to !== '/backups' || desktopBridge.isDesktop())).map((item) => {
            const Icon = item.icon
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.to === '/'}
                onClick={onCloseMobile}
                title={collapsed ? item.label : undefined}
                className={({ isActive }) =>
                  cn(
                    'flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-500',
                    isActive
                      ? 'bg-[#059669] text-white'
                      : 'text-slate-300 hover:bg-slate-800/80 hover:text-white',
                    collapsed && 'lg:justify-center lg:px-2',
                  )
                }
              >
                <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                {!collapsed && <span className="truncate">{item.label}</span>}
              </NavLink>
            )
              })}
            </div>
          ))}
        </nav>

        {/* Quiet Environment Status */}
        <div className="border-t border-slate-800 px-4 py-3">
          <div
            className={cn(
              'flex items-center gap-2 text-[11px] text-slate-400',
              collapsed && 'justify-center',
            )}
            title="Connected to SmartRetail FastAPI backend"
          >
            <span className="h-2 w-2 shrink-0 rounded-full bg-[#059669]" aria-hidden="true" />
            {!collapsed && <span className="truncate">SmartRetail API</span>}
          </div>
        </div>
      </aside>
    </>
  )
}

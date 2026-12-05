import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { useDesktopEnvironment } from '@/runtime/desktopEnvironmentContext'
import {
  AlertCircle,
  AlertTriangle,
  ArrowRight,
  IndianRupee,
  Loader2,
  PackageCheck,
  Receipt,
  TrendingUp,
} from 'lucide-react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { KpiCard } from '@/components/shared/KpiCard'
import { PageHeader } from '@/components/shared/PageHeader'
import { StockStatusBadge } from '@/components/shared/StockStatusBadge'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Label } from '@/components/ui/input'
import { Switch } from '@/components/ui/switch'
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { useApp } from '@/hooks/useApp'
import {
  analyticsService,
  type CategorySalesPoint,
  type RevenueTrendPoint,
  type TopSellingProduct,
} from '@/services/analyticsService'
import { ApiClientError } from '@/services/apiClient'
import type { DashboardMetrics, DateRangePreset } from '@/types'
import { getStockStatus } from '@/utils/calculations'
import { formatCompactINR, formatIndianDateTime, formatINR } from '@/utils/formatters'

const RANGE_LABELS: Record<DateRangePreset, string> = {
  '7d': 'Last 7 Days',
  '30d': 'Last 30 Days',
  '90d': 'Last 90 Days',
  all: 'All Time',
}

const EMPTY_METRICS: DashboardMetrics = {
  totalRevenue: 0,
  grossProfit: 0,
  profitMarginPercent: 0,
  totalTransactions: 0,
  averageOrderValue: 0,
  lowStockCount: 0,
  outOfStockCount: 0,
}

function truncateLabel(value: string, max = 18): string {
  return value.length > max ? `${value.slice(0, max - 1)}…` : value
}

export function OverviewPage() {
  const { user, settings, products, transactions } = useApp()
  const { isDesktop: isDesktopEnv, activeEnvironment } = useDesktopEnvironment()
  const isAdmin = user?.role === 'admin'
  const analyticsSource = isDesktopEnv
    ? activeEnvironment === 'demo'
      ? 'Isolated Demo SQLite'
      : 'Local SQLite (Real Store)'
    : 'PostgreSQL'
  const [range, setRange] = useState<DateRangePreset>('30d')
  const [excludeDemo, setExcludeDemo] = useState(false)
  const [kpis, setKpis] = useState<DashboardMetrics>(EMPTY_METRICS)
  const [trendData, setTrendData] = useState<RevenueTrendPoint[]>([])
  const [categoryData, setCategoryData] = useState<CategorySalesPoint[]>([])
  const [topProducts, setTopProducts] = useState<TopSellingProduct[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let active = true
    ;(async () => {
      setLoading(true)
      setError(null)
      try {
        const [summaryRes, trendRes, catRes, topRes] = await Promise.all([
          analyticsService.getSummary(range, excludeDemo),
          analyticsService.getRevenueTrend(range, excludeDemo),
          analyticsService.getSalesByCategory(range, excludeDemo),
          analyticsService.getTopSellingProducts(range, 5, excludeDemo),
        ])
        if (!active) return
        setKpis(summaryRes)
        setTrendData(trendRes)
        setCategoryData(catRes)
        setTopProducts(topRes)
      } catch (err) {
        if (!active) return
        setError(
          err instanceof ApiClientError
            ? err.message
            : 'Unable to load dashboard analytics from backend.',
        )
      } finally {
        if (active) setLoading(false)
      }
    })()
    return () => {
      active = false
    }
  }, [range, excludeDemo, transactions.length])

  const recentTransactions = useMemo(
    () =>
      (excludeDemo
        ? transactions.filter((t) => !t.isDemo && t.billType !== 'LEGACY_DEMO')
        : transactions
      ).slice(0, 6),
    [transactions, excludeDemo],
  )

  const lowStockAlerts = useMemo(
    () =>
      products
        .filter((p) => {
          const st = getStockStatus(p)
          return st === 'low_stock' || st === 'out_of_stock'
        })
        .sort((a, b) => a.stockQuantity - b.stockQuantity)
        .slice(0, 6),
    [products],
  )

  return (
    <div className="space-y-6">
      <PageHeader
        title="Business Overview"
        description={`${settings.storeName} · Live analytics computed from ${analyticsSource} (${RANGE_LABELS[range]}${excludeDemo ? ' · Actual Business Only' : ''}).`}
        actions={
          <div className="flex flex-wrap items-center gap-3">
            {loading && <Loader2 className="h-4 w-4 animate-spin text-slate-400" />}
            <div className="flex items-center gap-2 rounded-md border border-slate-200 bg-white px-2.5 py-1.5">
              <Switch
                id="overview-exclude-demo"
                checked={excludeDemo}
                onCheckedChange={setExcludeDemo}
              />
              <Label htmlFor="overview-exclude-demo" className="cursor-pointer text-xs text-slate-700">
                Actual business only
              </Label>
            </div>
            <Tabs value={range} onValueChange={(v) => setRange(v as DateRangePreset)}>
              <TabsList aria-label="Date range filter">
                <TabsTrigger value="7d">7D</TabsTrigger>
                <TabsTrigger value="30d">30D</TabsTrigger>
                <TabsTrigger value="90d">90D</TabsTrigger>
                <TabsTrigger value="all">All</TabsTrigger>
              </TabsList>
            </Tabs>
          </div>
        }
      />

      {error && (
        <div
          role="alert"
          className="flex items-center gap-2 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-xs font-medium text-red-700"
        >
          <AlertCircle className="h-4 w-4 shrink-0" />
          {error}
        </div>
      )}

      {/* KPI Row */}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard
          title="Net Revenue (Excl. Tax)"
          value={formatINR(kpis.totalRevenue)}
          subtitle={`Tax collected ${formatINR(kpis.taxCollected ?? 0)} · Avg gross bill (excl. tax) ${formatINR(kpis.averageOrderValue)}`}
          icon={IndianRupee}
          tone="emerald"
        />
        {isAdmin ? (
          <KpiCard
            title="Gross Profit"
            value={formatINR(kpis.grossProfit ?? 0)}
            subtitle={`${kpis.profitMarginPercent ?? 0}% gross margin (excl. tax & OpEx)`}
            icon={TrendingUp}
            tone="navy"
          />
        ) : (
          <KpiCard
            title="Tax Collected"
            value={formatINR(kpis.taxCollected ?? 0)}
            subtitle={settings.isGstRegistered ? 'GST Invoice Mode' : 'Unregistered Retail Mode'}
            icon={TrendingUp}
            tone="navy"
          />
        )}
        <KpiCard
          title="Total Transactions"
          value={String(kpis.totalTransactions)}
          subtitle={RANGE_LABELS[range]}
          icon={Receipt}
          tone="navy"
        />
        <KpiCard
          title="Low-Stock Alerts"
          value={String(kpis.lowStockCount + kpis.outOfStockCount)}
          subtitle={`${kpis.outOfStockCount} out of stock · ${kpis.lowStockCount} low`}
          icon={AlertTriangle}
          tone={kpis.outOfStockCount > 0 ? 'red' : 'amber'}
        />
      </div>

      {/* Charts Row */}
      <div className="grid gap-6 lg:grid-cols-12">
        <Card className="min-w-0 lg:col-span-7">
          <CardHeader className="border-b border-slate-100 pb-4">
            <CardTitle>Revenue & Gross Profit Trend</CardTitle>
            <CardDescription>
              Daily invoiced sales compared against gross profit ({RANGE_LABELS[range]})
            </CardDescription>
          </CardHeader>
          <CardContent className="pt-4">
            <div className="h-72 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={trendData} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                  <XAxis
                    dataKey="label"
                    tick={{ fontSize: 11, fill: '#64748B' }}
                    tickLine={false}
                    axisLine={{ stroke: '#E2E8F0' }}
                    minTickGap={24}
                  />
                  <YAxis
                    tickFormatter={(v: number) => formatCompactINR(v)}
                    tick={{ fontSize: 11, fill: '#64748B' }}
                    tickLine={false}
                    axisLine={false}
                    width={54}
                  />
                  <Tooltip
                    formatter={(
                      value: unknown,
                      name: unknown,
                      item?: { dataKey?: string | number | ((obj: unknown) => unknown) },
                    ) => [
                      formatINR(Number(value ?? 0)),
                      item?.dataKey === 'revenue' || name === 'Revenue' || name === 'revenue'
                        ? 'Revenue'
                        : 'Gross Profit',
                    ]}
                    contentStyle={{
                      borderRadius: '6px',
                      border: '1px solid #E2E8F0',
                      fontSize: '12px',
                      boxShadow: '0 4px 12px rgba(15, 23, 42, 0.08)',
                    }}
                  />
                  <Legend
                    verticalAlign="top"
                    align="right"
                    height={28}
                    iconType="plainline"
                    wrapperStyle={{ fontSize: '12px', color: '#475569' }}
                  />
                  <Line
                    type="monotone"
                    dataKey="revenue"
                    name="Revenue"
                    stroke="#059669"
                    strokeWidth={2}
                    dot={false}
                    activeDot={{ r: 4, fill: '#059669' }}
                  />
                  {isAdmin && (
                    <Line
                      type="monotone"
                      dataKey="profit"
                      name="Gross Profit"
                      stroke="#0F172A"
                      strokeWidth={1.75}
                      dot={false}
                      activeDot={{ r: 4, fill: '#0F172A' }}
                    />
                  )}
                </LineChart>
              </ResponsiveContainer>
            </div>
          </CardContent>
        </Card>

        <Card className="min-w-0 lg:col-span-5">
          <CardHeader className="border-b border-slate-100 pb-4">
            <CardTitle>Sales by Category</CardTitle>
            <CardDescription>Revenue contribution across store categories</CardDescription>
          </CardHeader>
          <CardContent className="pt-4">
            <div className="h-72 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={categoryData}
                  layout="vertical"
                  margin={{ top: 4, right: 16, left: 0, bottom: 0 }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" horizontal={false} />
                  <XAxis
                    type="number"
                    tickFormatter={(v: number) => formatCompactINR(v)}
                    tick={{ fontSize: 11, fill: '#64748B' }}
                    tickLine={false}
                    axisLine={{ stroke: '#E2E8F0' }}
                  />
                  <YAxis
                    dataKey="category"
                    type="category"
                    width={122}
                    tickFormatter={(val: string) => truncateLabel(val)}
                    tick={{ fontSize: 11, fill: '#334155' }}
                    tickLine={false}
                    axisLine={false}
                  />
                  <Tooltip
                    formatter={(value: unknown) => [formatINR(Number(value ?? 0)), 'Revenue']}
                    contentStyle={{
                      borderRadius: '6px',
                      border: '1px solid #E2E8F0',
                      fontSize: '12px',
                      boxShadow: '0 4px 12px rgba(15, 23, 42, 0.08)',
                    }}
                  />
                  <Bar dataKey="revenue" fill="#059669" radius={[0, 3, 3, 0]} barSize={18} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Bottom 3-Column Operational Panels */}
      <div className="grid gap-6 lg:grid-cols-12">
        <Card className="min-w-0 lg:col-span-4">
          <CardHeader className="flex flex-row items-center justify-between space-y-0 border-b border-slate-100 pb-3">
            <div className="min-w-0">
              <CardTitle>Top-Selling Products</CardTitle>
              <CardDescription>{RANGE_LABELS[range]}</CardDescription>
            </div>
            <Button asChild variant="ghost" size="sm" className="shrink-0">
              <Link to="/products">
                Catalog <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </Button>
          </CardHeader>
          <CardContent className="pt-3">
            {topProducts.length === 0 ? (
              <div className="flex flex-col items-center py-8 text-center">
                <Receipt className="h-5 w-5 text-slate-300" />
                <p className="mt-2 text-xs text-slate-500">
                  No product sales recorded in this period.
                </p>
              </div>
            ) : (
              <div className="divide-y divide-slate-100">
                {topProducts.map((item, idx) => (
                  <div
                    key={item.productId}
                    className="flex items-center justify-between gap-3 py-2.5 first:pt-0 last:pb-0"
                  >
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium text-slate-900">
                        {idx + 1}. {item.productName}
                      </p>
                      <p className="tabular-nums truncate text-xs text-slate-500">
                        {item.category} · {item.unitsSold} units
                      </p>
                    </div>
                    <span className="tabular-nums shrink-0 text-sm font-semibold text-slate-900">
                      {formatINR(item.revenue)}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>

        <Card className="min-w-0 lg:col-span-4">
          <CardHeader className="flex flex-row items-center justify-between space-y-0 border-b border-slate-100 pb-3">
            <div className="min-w-0">
              <CardTitle>Recent Transactions</CardTitle>
              <CardDescription>Latest POS bills</CardDescription>
            </div>
            <Button asChild variant="ghost" size="sm" className="shrink-0">
              <Link to="/transactions">
                View All <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </Button>
          </CardHeader>
          <CardContent className="pt-3">
            {recentTransactions.length === 0 ? (
              <div className="flex flex-col items-center py-8 text-center">
                <Receipt className="h-5 w-5 text-slate-300" />
                <p className="mt-2 text-xs text-slate-500">No transactions recorded yet.</p>
              </div>
            ) : (
              <div className="divide-y divide-slate-100">
                {recentTransactions.map((txn) => (
                  <div
                    key={txn.id}
                    className="flex items-center justify-between gap-3 py-2.5 first:pt-0 last:pb-0"
                  >
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <p className="truncate font-mono text-xs font-semibold text-slate-900">
                          {txn.invoiceNumber}
                        </p>
                        <Badge variant="secondary" className="text-[10px]">
                          {txn.paymentMethod}
                        </Badge>
                      </div>
                      <p className="truncate text-xs text-slate-500">
                        {txn.customerName} · {formatIndianDateTime(txn.createdAt)}
                      </p>
                    </div>
                    <span className="tabular-nums shrink-0 text-sm font-semibold text-slate-900">
                      {formatINR(txn.totalAmount)}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>

        <Card className="min-w-0 lg:col-span-4">
          <CardHeader className="flex flex-row items-center justify-between space-y-0 border-b border-slate-100 pb-3">
            <div className="min-w-0">
              <CardTitle>Low-Stock Alerts</CardTitle>
              <CardDescription>Items requiring replenishment</CardDescription>
            </div>
            <Button asChild variant="ghost" size="sm" className="shrink-0">
              <Link to="/inventory">
                Restock <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </Button>
          </CardHeader>
          <CardContent className="pt-3">
            {lowStockAlerts.length === 0 ? (
              <div className="flex flex-col items-center py-8 text-center">
                <PackageCheck className="h-5 w-5 text-emerald-600" />
                <p className="mt-2 text-xs text-slate-500">
                  All SKUs are above reorder thresholds.
                </p>
              </div>
            ) : (
              <div className="divide-y divide-slate-100">
                {lowStockAlerts.map((prod) => (
                  <div
                    key={prod.id}
                    className="flex items-center justify-between gap-3 py-2.5 first:pt-0 last:pb-0"
                  >
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium text-slate-900">{prod.name}</p>
                      <p className="tabular-nums truncate text-xs text-slate-500">
                        {prod.sku} · Qty {prod.stockQuantity} / Min {prod.reorderThreshold}
                      </p>
                    </div>
                    <StockStatusBadge status={getStockStatus(prod)} />
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  )
}

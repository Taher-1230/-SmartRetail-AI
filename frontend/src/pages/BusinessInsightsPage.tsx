import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  AlertCircle,
  AlertTriangle,
  ArrowRight,
  BarChart3,
  Boxes,
  IndianRupee,
  Info,
  Loader2,
  PackageX,
  TrendingUp,
} from 'lucide-react'
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { EmptyState } from '@/components/shared/EmptyState'
import { KpiCard } from '@/components/shared/KpiCard'
import { PageHeader } from '@/components/shared/PageHeader'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Label } from '@/components/ui/input'
import { Switch } from '@/components/ui/switch'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { useApp } from '@/hooks/useApp'
import { ApiClientError } from '@/services/apiClient'
import { insightsService, type BusinessInsightsResponse } from '@/services/insightsService'
import type { DateRangePreset } from '@/types'
import { formatCompactINR, formatINR } from '@/utils/formatters'

export function BusinessInsightsPage() {
  const { user, settings } = useApp()
  const isAdmin = user?.role === 'admin'

  const [range, setRange] = useState<DateRangePreset>('30d')
  const [excludeDemo, setExcludeDemo] = useState(true)
  const [insights, setInsights] = useState<BusinessInsightsResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let active = true
    insightsService
      .getInsights(range, excludeDemo)
      .then((res) => {
        if (!active) return
        setInsights(res)
        setError(null)
      })
      .catch((err) => {
        if (!active) return
        setError(
          err instanceof ApiClientError
            ? err.message
            : 'Unable to load Business Insights from backend.',
        )
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [range, excludeDemo])

  return (
    <div className="space-y-6">
      <PageHeader
        title="Business Insights"
        description={`${settings.storeName} · Database-backed descriptive analytics and deterministic restock rules.`}
        actions={
          <div className="flex flex-wrap items-center gap-3">
            {loading && <Loader2 className="h-4 w-4 animate-spin text-slate-400" />}
            <div className="flex items-center gap-2 rounded-md border border-slate-200 bg-white px-2.5 py-1.5">
              <Switch
                id="insights-exclude-demo"
                checked={excludeDemo}
                onCheckedChange={setExcludeDemo}
              />
              <Label htmlFor="insights-exclude-demo" className="cursor-pointer text-xs text-slate-700">
                Exclude demo sales
              </Label>
            </div>
            <Tabs value={range} onValueChange={(v) => setRange(v as DateRangePreset)}>
              <TabsList aria-label="Insights date window">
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

      {insights && (
        <>
          <div className="flex items-start gap-2.5 rounded-lg border border-slate-200 bg-slate-50 px-4 py-2.5 text-xs text-slate-700">
            <Info className="mt-0.5 h-4 w-4 shrink-0 text-[#059669]" />
            <span>{insights.historyNote}</span>
          </div>

          {/* KPI Summary */}
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <KpiCard
              title="Net Sales Revenue"
              value={formatINR(insights.summary.totalRevenue)}
              subtitle={`${insights.summary.totalTransactions} invoice(s) in window`}
              icon={IndianRupee}
              tone="emerald"
            />
            {isAdmin ? (
              <KpiCard
                title="Gross Profit"
                value={formatINR(insights.summary.grossProfit ?? 0)}
                subtitle={`${insights.summary.profitMarginPercent ?? 0}% margin (excl. tax & OpEx)`}
                icon={TrendingUp}
                tone="navy"
              />
            ) : (
              <KpiCard
                title="Avg Gross Bill (Excl. Tax)"
                value={formatINR(insights.summary.averageOrderValue)}
                subtitle="Before returns · gross profit restricted to admins"
                icon={BarChart3}
                tone="navy"
              />
            )}
            <KpiCard
              title="Low-Stock SKUs"
              value={String(insights.summary.lowStockCount)}
              subtitle="Active SKUs at/below threshold"
              icon={AlertTriangle}
              tone="amber"
            />
            <KpiCard
              title="Out-of-Stock SKUs"
              value={String(insights.summary.outOfStockCount)}
              subtitle="Requires immediate replenishment"
              icon={PackageX}
              tone="red"
            />
          </div>

          {/* Sales Trend & Category Performance */}
          <div className="grid gap-6 lg:grid-cols-12">
            <Card className="min-w-0 lg:col-span-7">
              <CardHeader>
                <CardTitle>Sales Trend</CardTitle>
                <CardDescription>
                  Return-adjusted net revenue{isAdmin ? ' and gross profit' : ''} from live records.
                </CardDescription>
              </CardHeader>
              <CardContent>
                {insights.salesTrend.length === 0 ? (
                  <EmptyState
                    icon={BarChart3}
                    title="No actual sales in window"
                    description="Completed retail invoices appear here automatically once recorded."
                  />
                ) : (
                  <div className="h-[260px] w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart data={insights.salesTrend}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                        <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#64748B' }} />
                        <YAxis
                          tickFormatter={(v) => formatCompactINR(Number(v))}
                          tick={{ fontSize: 11, fill: '#64748B' }}
                          width={64}
                        />
                        <Tooltip formatter={(val) => formatINR(Number(val ?? 0))} />
                        <Legend />
                        <Line
                          type="monotone"
                          dataKey="revenue"
                          name="Net Revenue"
                          stroke="#059669"
                          strokeWidth={2}
                          dot={false}
                        />
                        {isAdmin && (
                          <Line
                            type="monotone"
                            dataKey="profit"
                            name="Gross Profit"
                            stroke="#0F172A"
                            strokeWidth={2}
                            dot={false}
                          />
                        )}
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                )}
              </CardContent>
            </Card>

            <Card className="min-w-0 lg:col-span-5">
              <CardHeader>
                <CardTitle>Category Performance</CardTitle>
                <CardDescription>Units sold &amp; net revenue by retail category.</CardDescription>
              </CardHeader>
              <CardContent>
                {insights.categoryPerformance.length === 0 ? (
                  <EmptyState
                    icon={Boxes}
                    title="No category sales yet"
                    description="Record non-demo transactions to compare category performance."
                  />
                ) : (
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>Category</TableHead>
                        <TableHead className="text-right">Units</TableHead>
                        <TableHead className="text-right">Net Revenue</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {insights.categoryPerformance.map((row) => (
                        <TableRow key={row.category}>
                          <TableCell className="text-xs font-medium text-slate-900">
                            {row.category}
                          </TableCell>
                          <TableCell className="tabular-nums text-right text-xs text-slate-600">
                            {row.unitsSold}
                          </TableCell>
                          <TableCell className="tabular-nums text-right text-xs font-semibold text-slate-900">
                            {formatINR(row.revenue)}
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                )}
              </CardContent>
            </Card>
          </div>

          {/* Bestsellers & Slow-Moving */}
          <div className="grid gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Bestselling Products</CardTitle>
                <CardDescription>Top revenue-generating SKUs in the selected window.</CardDescription>
              </CardHeader>
              <CardContent>
                {insights.bestsellingProducts.length === 0 ? (
                  <EmptyState
                    icon={TrendingUp}
                    title="No actual sales recorded"
                    description="Top-selling SKUs populate once real invoices exist."
                  />
                ) : (
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>Product</TableHead>
                        <TableHead className="text-right">Units</TableHead>
                        <TableHead className="text-right">Net Revenue</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {insights.bestsellingProducts.map((p) => (
                        <TableRow key={p.productId}>
                          <TableCell>
                            <p className="text-xs font-semibold text-slate-900">{p.productName}</p>
                            <p className="font-mono text-[11px] text-slate-500">{p.sku}</p>
                          </TableCell>
                          <TableCell className="tabular-nums text-right text-xs font-medium">
                            {p.unitsSold}
                          </TableCell>
                          <TableCell className="tabular-nums text-right text-xs font-semibold text-[#059669]">
                            {formatINR(p.revenue)}
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Slow-Moving Products</CardTitle>
                <CardDescription>
                  High shelf stock with low/zero sales velocity (requires ≥5 window sales).
                </CardDescription>
              </CardHeader>
              <CardContent>
                {!insights.hasSufficientHistory ? (
                  <EmptyState
                    icon={Info}
                    title="Insufficient genuine sales history"
                    description="At least 5 non-demo invoices in the selected window are required before identifying slow-moving SKUs."
                  />
                ) : insights.slowMovingProducts.length === 0 ? (
                  <EmptyState
                    icon={Boxes}
                    title="No slow-moving stock flagged"
                    description="All in-stock SKUs recorded healthy movement in this window."
                  />
                ) : (
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>Product</TableHead>
                        <TableHead className="text-right">On Hand</TableHead>
                        <TableHead className="text-right">Units Sold</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {insights.slowMovingProducts.map((p) => (
                        <TableRow key={p.productId}>
                          <TableCell>
                            <p className="text-xs font-semibold text-slate-900">{p.productName}</p>
                            <p className="font-mono text-[11px] text-slate-500">{p.sku}</p>
                          </TableCell>
                          <TableCell className="tabular-nums text-right text-xs font-semibold">
                            {p.stockQuantity}
                          </TableCell>
                          <TableCell className="tabular-nums text-right text-xs text-slate-500">
                            {p.unitsSoldInWindow}
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                )}
              </CardContent>
            </Card>
          </div>

          {/* Transparent Rule-Based Restocking Recommendations */}
          <Card>
            <CardHeader className="flex flex-row items-center justify-between gap-4">
              <div>
                <CardTitle>Rule-Based Restocking Alerts</CardTitle>
                <CardDescription>
                  Deterministic threshold &amp; 14-day sales-cover rules (no black-box AI estimates).
                </CardDescription>
              </div>
              <Button asChild variant="outline" size="sm">
                <Link to="/inventory">
                  Open Inventory <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </Button>
            </CardHeader>
            <CardContent>
              {insights.restockRecommendations.length === 0 ? (
                <EmptyState
                  icon={Boxes}
                  title="All inventory thresholds satisfied"
                  description="No active SKUs currently breach reorder thresholds or 10-day cover limits."
                />
              ) : (
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Product</TableHead>
                      <TableHead>Rule</TableHead>
                      <TableHead className="text-right">Stock / Threshold</TableHead>
                      <TableHead className="text-right">Suggested Order</TableHead>
                      <TableHead>Rationale</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {insights.restockRecommendations.map((rec) => (
                      <TableRow key={rec.productId}>
                        <TableCell>
                          <p className="text-xs font-semibold text-slate-900">{rec.productName}</p>
                          <p className="font-mono text-[11px] text-slate-500">{rec.sku}</p>
                        </TableCell>
                        <TableCell>
                          <Badge
                            variant={
                              rec.ruleTriggered === 'OUT_OF_STOCK'
                                ? 'destructive'
                                : rec.ruleTriggered === 'BELOW_REORDER_THRESHOLD'
                                  ? 'warning'
                                  : 'secondary'
                            }
                          >
                            {rec.ruleTriggered}
                          </Badge>
                        </TableCell>
                        <TableCell className="tabular-nums text-right text-xs">
                          {rec.currentStock} / {rec.reorderThreshold}
                        </TableCell>
                        <TableCell className="tabular-nums text-right text-xs font-bold text-[#059669]">
                          +{rec.suggestedOrderQty}
                        </TableCell>
                        <TableCell className="max-w-md text-xs text-slate-600">
                          {rec.rationale}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              )}
            </CardContent>
          </Card>
        </>
      )}
    </div>
  )
}

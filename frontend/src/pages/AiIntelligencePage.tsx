import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  ArrowRight,
  BrainCircuit,
  Info,
  Layers,
  LineChart as LineChartIcon,
  PackageCheck,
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
import { PageHeader } from '@/components/shared/PageHeader'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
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
import { aiService } from '@/services/aiService'
import { formatCompactINR, formatINR } from '@/utils/formatters'

interface ForecastTooltipPayloadItem {
  dataKey?: string
  name?: string
  value?: number | null
  color?: string
}

function ForecastTooltip({
  active,
  payload,
  label,
}: {
  active?: boolean
  payload?: ForecastTooltipPayloadItem[]
  label?: string
}) {
  if (!active || !payload || payload.length === 0) return null
  const validItems = payload.filter(
    (entry) => entry.value !== null && entry.value !== undefined,
  )
  if (validItems.length === 0) return null

  return (
    <div className="rounded-md border border-slate-200 bg-white px-3 py-2 text-xs shadow-md">
      <p className="mb-1.5 font-semibold text-slate-900">{label}</p>
      <div className="space-y-1">
        {validItems.map((entry) => (
          <div key={entry.dataKey} className="flex items-center justify-between gap-4">
            <span className="flex items-center gap-1.5 text-slate-600">
              <span
                className="h-2 w-2 rounded-full"
                style={{ backgroundColor: entry.color ?? '#0F172A' }}
              />
              {entry.name}
            </span>
            <span className="tabular-nums font-semibold text-slate-900">
              {formatINR(Number(entry.value ?? 0))}
            </span>
          </div>
        ))}
      </div>
    </div>
  )
}

export function AiIntelligencePage() {
  const { products, transactions } = useApp()
  const [horizon, setHorizon] = useState<'7' | '30'>('7')

  const horizonNum = horizon === '7' ? 7 : 30

  const forecast = useMemo(
    () => aiService.getForecast(transactions, horizonNum),
    [transactions, horizonNum],
  )

  const forecastSeries = forecast.points
  const projectedRevenue = forecast.projectedRevenue
  const modelMetrics = forecast.metrics

  const restockRecommendations = useMemo(
    () => aiService.getRestockRecommendations(products, transactions),
    [products, transactions],
  )

  const marketBasketPairs = useMemo(
    () => aiService.getMarketBasketPairs(transactions, 6),
    [transactions],
  )

  return (
    <div className="space-y-6">
      <PageHeader
        title="AI Retail Intelligence"
        description="Sales forecasting, automated restocking guidance, and market basket affinity insights."
        actions={<Badge variant="warning">Simulated Demo Output · Day 1</Badge>}
      />

      {/* Explicit Simulated Data Disclaimer */}
      <div
        role="note"
        className="flex items-start gap-3 rounded-lg border border-amber-200 bg-amber-50 p-4 text-xs text-amber-900"
      >
        <Info className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" aria-hidden="true" />
        <div>
          <p className="font-semibold">
            Simulated Demo Intelligence — No Real ML Model Trained Yet
          </p>
          <p className="mt-0.5 leading-relaxed text-amber-800">
            Forecasts, confidence bands, and evaluation metrics below are simulated client-side
            heuristics derived from local mock transactions for Day 1 review. Real time-series
            forecasting and Apriori/FP-Growth pipelines will be integrated in Days 3–4.
          </p>
        </div>
      </div>

      {/* Forecast Section */}
      <Card className="min-w-0">
        <CardHeader className="flex flex-col gap-3 border-b border-slate-100 pb-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <CardTitle className="flex items-center gap-2">
              <LineChartIcon className="h-4 w-4 text-[#059669]" />
              Historical vs. Predicted Sales ({horizon}-Day Forecast — Simulated)
            </CardTitle>
            <CardDescription className="tabular-nums mt-1">
              Projected {horizon}-day revenue: <strong>{formatINR(projectedRevenue)}</strong>{' '}
              (simulated weekend seasonality & confidence interval)
            </CardDescription>
          </div>

          <Tabs value={horizon} onValueChange={(v) => setHorizon(v as '7' | '30')}>
            <TabsList aria-label="Forecast horizon">
              <TabsTrigger value="7">7-Day Forecast</TabsTrigger>
              <TabsTrigger value="30">30-Day Forecast</TabsTrigger>
            </TabsList>
          </Tabs>
        </CardHeader>
        <CardContent className="pt-4">
          <div className="h-80 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={forecastSeries} margin={{ top: 8, right: 16, left: 0, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                <XAxis
                  dataKey="label"
                  tick={{ fontSize: 11, fill: '#64748B' }}
                  tickLine={false}
                  axisLine={{ stroke: '#E2E8F0' }}
                  minTickGap={20}
                />
                <YAxis
                  tickFormatter={(v: number) => formatCompactINR(v)}
                  tick={{ fontSize: 11, fill: '#64748B' }}
                  tickLine={false}
                  axisLine={false}
                  width={56}
                />
                <Tooltip content={<ForecastTooltip />} />
                <Legend
                  verticalAlign="top"
                  align="right"
                  height={28}
                  iconType="plainline"
                  wrapperStyle={{ fontSize: '12px', color: '#475569' }}
                />
                <Line
                  type="monotone"
                  dataKey="historicalSales"
                  name="Historical Revenue"
                  stroke="#0F172A"
                  strokeWidth={2}
                  dot={false}
                  connectNulls={false}
                />
                <Line
                  type="monotone"
                  dataKey="predictedSales"
                  name="Simulated Forecast"
                  stroke="#059669"
                  strokeWidth={2.25}
                  strokeDasharray="5 4"
                  dot={false}
                  connectNulls
                />
                <Line
                  type="monotone"
                  dataKey="upperBound"
                  name="Upper Band"
                  stroke="#94A3B8"
                  strokeWidth={1}
                  strokeDasharray="2 3"
                  dot={false}
                  connectNulls={false}
                />
                <Line
                  type="monotone"
                  dataKey="lowerBound"
                  name="Lower Band"
                  stroke="#94A3B8"
                  strokeWidth={1}
                  strokeDasharray="2 3"
                  dot={false}
                  connectNulls={false}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </CardContent>
      </Card>

      {/* Simulated Model Metrics */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {modelMetrics.map((metric) => (
          <Card key={metric.name}>
            <CardContent className="p-4">
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-medium text-slate-500">{metric.name}</span>
                <BrainCircuit className="h-4 w-4 shrink-0 text-slate-400" />
              </div>
              <p className="tabular-nums mt-1.5 text-xl font-semibold text-slate-900">
                {metric.value}
              </p>
              <p className="mt-0.5 text-[11px] font-medium text-[#059669]">{metric.benchmark}</p>
              <p className="mt-1 text-[11px] leading-relaxed text-slate-500">
                {metric.description}
              </p>
            </CardContent>
          </Card>
        ))}
      </div>

      {/* Restocking + Market Basket Grid */}
      <div className="grid gap-6 xl:grid-cols-12">
        {/* Product Restocking Recommendations */}
        <Card className="min-w-0 overflow-hidden xl:col-span-7">
          <CardHeader className="flex flex-row items-center justify-between space-y-0 border-b border-slate-100 pb-4">
            <div className="min-w-0">
              <CardTitle className="flex items-center gap-2">
                <PackageCheck className="h-4 w-4 text-[#059669]" />
                Product Restocking Recommendations (Simulated)
              </CardTitle>
              <CardDescription className="mt-1">
                21-day target stock coverage calculated from live stock and 30-day velocity.
              </CardDescription>
            </div>
            <Button asChild variant="outline" size="sm" className="shrink-0">
              <Link to="/inventory">
                Adjust Stock <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </Button>
          </CardHeader>
          {restockRecommendations.length === 0 ? (
            <div className="p-6">
              <EmptyState
                icon={PackageCheck}
                title="No urgent restocks required"
                description="All active SKUs currently hold sufficient stock coverage above their reorder thresholds."
              />
            </div>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Product</TableHead>
                  <TableHead className="text-right">Stock</TableHead>
                  <TableHead className="text-right">Runway</TableHead>
                  <TableHead className="text-right">Suggested Order</TableHead>
                  <TableHead>Urgency</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {restockRecommendations.slice(0, 8).map((rec) => (
                  <TableRow key={rec.productId}>
                    <TableCell>
                      <div className="min-w-[180px]">
                        <p className="font-medium text-slate-900">{rec.productName}</p>
                        <p className="tabular-nums text-xs text-slate-500">
                          {rec.sku} · {rec.avgDailySales}/day avg
                        </p>
                      </div>
                    </TableCell>
                    <TableCell className="tabular-nums whitespace-nowrap text-right text-xs font-semibold text-slate-900">
                      {rec.currentStock} / {rec.reorderThreshold}
                    </TableCell>
                    <TableCell className="tabular-nums whitespace-nowrap text-right text-xs text-slate-600">
                      {rec.daysUntilStockout} days
                    </TableCell>
                    <TableCell className="tabular-nums whitespace-nowrap text-right">
                      <p className="font-semibold text-slate-900">+{rec.suggestedReorderQty} units</p>
                      <p className="text-[11px] text-slate-500">{formatINR(rec.estimatedCost)}</p>
                    </TableCell>
                    <TableCell className="whitespace-nowrap">
                      <Badge
                        variant={
                          rec.urgency === 'Critical'
                            ? 'destructive'
                            : rec.urgency === 'High'
                              ? 'warning'
                              : 'secondary'
                        }
                      >
                        {rec.urgency}
                      </Badge>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </Card>

        {/* Frequently Bought Together */}
        <Card className="min-w-0 xl:col-span-5">
          <CardHeader className="border-b border-slate-100 pb-4">
            <CardTitle className="flex items-center gap-2">
              <Layers className="h-4 w-4 text-[#059669]" />
              Frequently Bought Together (Simulated Rules)
            </CardTitle>
            <CardDescription className="mt-1">
              Co-occurrence bundles computed from your store transaction baskets.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 pt-4">
            {marketBasketPairs.length === 0 ? (
              <EmptyState
                icon={Layers}
                title="Not enough multi-item baskets"
                description="Complete more multi-item sales in Point of Sale to observe product pairing rules."
              />
            ) : (
              marketBasketPairs.map((pair) => (
                <div
                  key={pair.id}
                  className="rounded-md border border-slate-200 bg-slate-50/60 p-3"
                >
                  <div className="flex flex-wrap items-center gap-1.5 text-xs font-semibold text-slate-900">
                    <span>{pair.antecedentName}</span>
                    <span className="text-[#059669]">+</span>
                    <span>{pair.consequentName}</span>
                  </div>
                  <div className="tabular-nums mt-2 flex flex-wrap items-center gap-2 text-[11px] text-slate-600">
                    <Badge variant="outline">Co-buys: {pair.coOccurrences}</Badge>
                    <Badge variant="outline">Support: {pair.support}%</Badge>
                    <Badge variant="outline">Confidence: {pair.confidence}%</Badge>
                    <Badge variant="default">Lift: {pair.lift}x</Badge>
                  </div>
                </div>
              ))
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  )
}

import type {
  Forecast,
  ForecastPoint,
  MarketBasketPair,
  ModelMetric,
  Product,
  RestockRecommendation,
  Transaction,
} from '@/types'
import { filterTransactionsByRange } from '@/utils/calculations'
import { formatShortChartDate } from '@/utils/formatters'

/**
 * Simulated AI Intelligence service for Day 1 demonstration.
 * Note: Predictions, restock velocities, and basket rules are simulated heuristics
 * derived from local mock state — NOT trained ML models.
 * Day 3-4 ML pipeline targets:
 * - GET /api/v1/ai/forecast?horizon=7|30
 * - GET /api/v1/ai/restock-recommendations
 * - GET /api/v1/ai/market-basket
 */
export const aiService = {
  getForecast(transactions: Transaction[], horizonDays: 7 | 30): Forecast {
    const points = this.getSimulatedForecast(transactions, horizonDays)
    const projectedRevenue = points
      .filter((pt) => pt.historicalSales === null && pt.predictedSales !== null)
      .reduce((sum, pt) => sum + (pt.predictedSales ?? 0), 0)

    return {
      horizonDays,
      generatedAt: new Date().toISOString(),
      isSimulated: true,
      modelName: 'Seasonal Heuristic Baseline (Day 1 Demo)',
      projectedRevenue,
      points,
      metrics: this.getSimulatedModelMetrics(),
    }
  },

  getSimulatedForecast(
    transactions: Transaction[],
    horizonDays: 7 | 30,
  ): ForecastPoint[] {
    const recent30 = filterTransactionsByRange(transactions, '30d')
    const byDay = new Map<string, number>()

    const now = new Date()
    const historyWindow = horizonDays === 7 ? 14 : 30

    for (let i = historyWindow - 1; i >= 0; i--) {
      const d = new Date(now)
      d.setDate(d.getDate() - i)
      byDay.set(d.toISOString().slice(0, 10), 0)
    }

    for (const txn of recent30) {
      const key = txn.createdAt.slice(0, 10)
      if (byDay.has(key)) {
        byDay.set(key, (byDay.get(key) ?? 0) + txn.totalAmount)
      }
    }

    const historicalEntries = Array.from(byDay.entries()).sort((a, b) => a[0].localeCompare(b[0]))
    const nonZeroDays = historicalEntries.filter(([, val]) => val > 0)
    const baselineDaily =
      nonZeroDays.length > 0
        ? nonZeroDays.reduce((sum, [, val]) => sum + val, 0) / historicalEntries.length
        : 8500

    const points: ForecastPoint[] = historicalEntries.map(([dateKey, revenue]) => ({
      date: dateKey,
      label: formatShortChartDate(dateKey),
      historicalSales: revenue,
      predictedSales: null,
      lowerBound: null,
      upperBound: null,
    }))

    // Connect last historical point into predicted series seamlessly
    const lastHist = points[points.length - 1]
    if (lastHist) {
      lastHist.predictedSales = lastHist.historicalSales
    }

    for (let step = 1; step <= horizonDays; step++) {
      const futureDate = new Date(now)
      futureDate.setDate(futureDate.getDate() + step)
      const dayOfWeek = futureDate.getDay()
      const weekendBoost = dayOfWeek === 0 || dayOfWeek === 6 ? 1.24 : 0.94
      const gentleGrowth = 1 + step * 0.004
      const cyclicWave = 1 + Math.sin(step * 0.65) * 0.08
      const predicted = Math.round(baselineDaily * weekendBoost * gentleGrowth * cyclicWave)
      const bandWidth = Math.round(predicted * 0.14)

      points.push({
        date: futureDate.toISOString().slice(0, 10),
        label: formatShortChartDate(futureDate.toISOString()),
        historicalSales: null,
        predictedSales: predicted,
        lowerBound: Math.max(0, predicted - bandWidth),
        upperBound: predicted + bandWidth,
      })
    }

    return points
  },

  getRestockRecommendations(
    products: Product[],
    transactions: Transaction[],
  ): RestockRecommendation[] {
    const recent30 = filterTransactionsByRange(transactions, '30d')
    const units30d = new Map<string, number>()

    for (const txn of recent30) {
      for (const item of txn.items) {
        units30d.set(item.productId, (units30d.get(item.productId) ?? 0) + item.quantity)
      }
    }

    const recommendations: RestockRecommendation[] = []

    for (const product of products) {
      const soldLast30 = units30d.get(product.id) ?? 0
      const avgDailySales = Math.max(0.25, Math.round((soldLast30 / 30) * 100) / 100)
      const daysUntilStockout =
        product.stockQuantity <= 0 ? 0 : Math.round(product.stockQuantity / avgDailySales)

      const isLowOrOut = product.stockQuantity <= product.reorderThreshold
      const isFastMover = daysUntilStockout <= 14

      if (!isLowOrOut && !isFastMover) continue

      const targetCoverDays = 21
      const targetUnits = Math.max(
        product.reorderThreshold * 2,
        Math.ceil(avgDailySales * targetCoverDays),
      )
      const suggestedReorderQty = Math.max(5, targetUnits - product.stockQuantity)

      let urgency: RestockRecommendation['urgency'] = 'Moderate'
      if (product.stockQuantity === 0 || daysUntilStockout <= 3) urgency = 'Critical'
      else if (product.stockQuantity <= product.reorderThreshold) urgency = 'High'

      recommendations.push({
        productId: product.id,
        productName: product.name,
        sku: product.sku,
        category: product.category,
        currentStock: product.stockQuantity,
        reorderThreshold: product.reorderThreshold,
        avgDailySales,
        daysUntilStockout,
        suggestedReorderQty,
        estimatedCost: suggestedReorderQty * product.purchasePrice,
        urgency,
      })
    }

    const priorityRank = { Critical: 0, High: 1, Moderate: 2 }
    return recommendations.sort(
      (a, b) =>
        priorityRank[a.urgency] - priorityRank[b.urgency] ||
        a.daysUntilStockout - b.daysUntilStockout,
    )
  },

  getMarketBasketPairs(transactions: Transaction[], limit = 6): MarketBasketPair[] {
    const totalTxns = Math.max(1, transactions.length)
    const productCounts = new Map<string, { name: string; category: Product['category']; count: number }>()
    const pairCounts = new Map<
      string,
      {
        aId: string
        aName: string
        aCat: Product['category']
        bId: string
        bName: string
        bCat: Product['category']
        count: number
      }
    >()

    for (const txn of transactions) {
      const uniqueItems = Array.from(
        new Map(txn.items.map((item) => [item.productId, item])).values(),
      )

      for (const item of uniqueItems) {
        const prev = productCounts.get(item.productId) ?? {
          name: item.productName,
          category: item.category,
          count: 0,
        }
        prev.count += 1
        productCounts.set(item.productId, prev)
      }

      for (let i = 0; i < uniqueItems.length; i++) {
        for (let j = i + 1; j < uniqueItems.length; j++) {
          const first = uniqueItems[i]
          const second = uniqueItems[j]
          const [a, b] =
            first.productId < second.productId ? [first, second] : [second, first]
          const key = `${a.productId}__${b.productId}`
          const prevPair = pairCounts.get(key) ?? {
            aId: a.productId,
            aName: a.productName,
            aCat: a.category,
            bId: b.productId,
            bName: b.productName,
            bCat: b.category,
            count: 0,
          }
          prevPair.count += 1
          pairCounts.set(key, prevPair)
        }
      }
    }

    const pairs: MarketBasketPair[] = []
    pairCounts.forEach((pair, key) => {
      if (pair.count < 2) return
      const countA = productCounts.get(pair.aId)?.count ?? 1
      const countB = productCounts.get(pair.bId)?.count ?? 1
      const support = Math.round((pair.count / totalTxns) * 1000) / 10
      const confidence = Math.round((pair.count / countA) * 1000) / 10
      const probB = countB / totalTxns
      const lift = Math.round((pair.count / countA / Math.max(0.01, probB)) * 100) / 100

      pairs.push({
        id: key,
        antecedentName: pair.aName,
        antecedentCategory: pair.aCat,
        consequentName: pair.bName,
        consequentCategory: pair.bCat,
        support,
        confidence,
        lift,
        coOccurrences: pair.count,
      })
    })

    return pairs.sort((a, b) => b.coOccurrences - a.coOccurrences || b.lift - a.lift).slice(0, limit)
  },

  getSimulatedModelMetrics(): ModelMetric[] {
    return [
      {
        name: 'MAPE (Simulated Baseline)',
        value: '11.4%',
        benchmark: 'Target < 15%',
        description: 'Mean Absolute Percentage Error on simulated 90-day validation split.',
      },
      {
        name: 'RMSE (Simulated)',
        value: '₹1,840',
        benchmark: 'Daily Revenue',
        description: 'Root Mean Squared Error of daily store revenue projection.',
      },
      {
        name: 'R² Fit Score (Simulated)',
        value: '0.84',
        benchmark: 'Target > 0.75',
        description: 'Simulated variance explained by day-of-week & festive seasonality.',
      },
      {
        name: 'Forecast Horizon',
        value: '7D / 30D',
        benchmark: 'Mock Heuristic',
        description: 'Real LightGBM/Prophet training scheduled for Day 3–4.',
      },
    ]
  },
}

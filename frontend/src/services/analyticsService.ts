import {
  PRODUCT_CATEGORIES,
  type DashboardMetrics,
  type DateRangePreset,
  type Product,
  type ProductCategory,
  type Transaction,
} from '@/types'
import { filterTransactionsByRange, getStockStatus } from '@/utils/calculations'
import { formatShortChartDate } from '@/utils/formatters'

export type DashboardKPIs = DashboardMetrics

export interface RevenueTrendPoint {
  dateKey: string
  label: string
  revenue: number
  profit: number
  transactions: number
}

export interface CategorySalesPoint {
  category: ProductCategory
  revenue: number
  unitsSold: number
}

export interface TopSellingProduct {
  productId: string
  productName: string
  sku: string
  category: ProductCategory
  unitsSold: number
  revenue: number
}

/**
 * Business intelligence aggregations computed from live shared state.
 * Day 2 FastAPI targets:
 * - GET /api/v1/analytics/overview?range=30d
 */
export const analyticsService = {
  getKPIs(
    products: Product[],
    transactions: Transaction[],
    range: DateRangePreset,
  ): DashboardKPIs {
    const filtered = filterTransactionsByRange(transactions, range)
    const totalRevenue = filtered.reduce((sum, txn) => sum + txn.totalAmount, 0)
    const grossProfit = filtered.reduce((sum, txn) => sum + txn.grossProfit, 0)
    const totalTransactions = filtered.length
    const averageOrderValue = totalTransactions > 0 ? Math.round(totalRevenue / totalTransactions) : 0
    const profitMarginPercent =
      totalRevenue > 0 ? Math.round((grossProfit / totalRevenue) * 1000) / 10 : 0

    let lowStockCount = 0
    let outOfStockCount = 0
    for (const product of products) {
      const status = getStockStatus(product)
      if (status === 'low_stock') lowStockCount += 1
      else if (status === 'out_of_stock') outOfStockCount += 1
    }

    return {
      totalRevenue,
      grossProfit,
      profitMarginPercent,
      totalTransactions,
      averageOrderValue,
      lowStockCount,
      outOfStockCount,
    }
  },

  getRevenueTrend(transactions: Transaction[], range: DateRangePreset): RevenueTrendPoint[] {
    const filtered = filterTransactionsByRange(transactions, range)
    const byDay = new Map<string, RevenueTrendPoint>()

    // Pre-seed days for fixed ranges so the chart shows continuous timelines
    if (range !== 'all') {
      const days = range === '7d' ? 7 : range === '30d' ? 30 : 90
      const now = new Date()
      for (let i = days - 1; i >= 0; i--) {
        const d = new Date(now)
        d.setDate(d.getDate() - i)
        const key = d.toISOString().slice(0, 10)
        byDay.set(key, {
          dateKey: key,
          label: formatShortChartDate(d.toISOString()),
          revenue: 0,
          profit: 0,
          transactions: 0,
        })
      }
    }

    for (const txn of filtered) {
      const key = txn.createdAt.slice(0, 10)
      const existing = byDay.get(key) ?? {
        dateKey: key,
        label: formatShortChartDate(txn.createdAt),
        revenue: 0,
        profit: 0,
        transactions: 0,
      }
      existing.revenue += txn.totalAmount
      existing.profit += txn.grossProfit
      existing.transactions += 1
      byDay.set(key, existing)
    }

    return Array.from(byDay.values()).sort((a, b) => a.dateKey.localeCompare(b.dateKey))
  },

  getSalesByCategory(transactions: Transaction[], range: DateRangePreset): CategorySalesPoint[] {
    const filtered = filterTransactionsByRange(transactions, range)
    const map = new Map<ProductCategory, CategorySalesPoint>()
    for (const cat of PRODUCT_CATEGORIES) {
      map.set(cat, { category: cat, revenue: 0, unitsSold: 0 })
    }

    for (const txn of filtered) {
      for (const item of txn.items) {
        const entry = map.get(item.category)
        if (entry) {
          entry.revenue += item.lineTotal
          entry.unitsSold += item.quantity
        }
      }
    }

    return Array.from(map.values()).sort((a, b) => b.revenue - a.revenue)
  },

  getTopSellingProducts(
    transactions: Transaction[],
    range: DateRangePreset,
    limit = 5,
  ): TopSellingProduct[] {
    const filtered = filterTransactionsByRange(transactions, range)
    const map = new Map<string, TopSellingProduct>()

    for (const txn of filtered) {
      for (const item of txn.items) {
        const existing = map.get(item.productId) ?? {
          productId: item.productId,
          productName: item.productName,
          sku: item.sku,
          category: item.category,
          unitsSold: 0,
          revenue: 0,
        }
        existing.unitsSold += item.quantity
        existing.revenue += item.lineTotal
        map.set(item.productId, existing)
      }
    }

    return Array.from(map.values())
      .sort((a, b) => b.revenue - a.revenue)
      .slice(0, limit)
  },
}

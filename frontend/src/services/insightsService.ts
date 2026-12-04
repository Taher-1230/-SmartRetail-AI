import { apiClient } from '@/services/apiClient'
import type { CategorySalesPoint, RevenueTrendPoint, TopSellingProduct } from '@/services/analyticsService'
import type { DashboardMetrics, DateRangePreset } from '@/types'

export interface StockAlertItem {
  productId: string
  productName: string
  sku: string
  category: string
  stockQuantity: number
  reorderThreshold: number
  sellingPrice: number
}

export interface SlowMovingProduct {
  productId: string
  productName: string
  sku: string
  category: string
  stockQuantity: number
  unitsSoldInWindow: number
  revenueInWindow: number
}

export interface RestockRuleRecommendation {
  productId: string
  productName: string
  sku: string
  category: string
  currentStock: number
  reorderThreshold: number
  unitsSoldInWindow: number
  avgDailyUnits: number
  estimatedDaysOfCover: number | null
  suggestedOrderQty: number
  ruleTriggered: string
  rationale: string
}

export interface BusinessInsightsResponse {
  rangeKey: string
  excludeDemo: boolean
  actualTransactionsCount: number
  demoTransactionsExcludedCount: number
  hasSufficientHistory: boolean
  historyNote: string
  summary: DashboardMetrics
  salesTrend: RevenueTrendPoint[]
  categoryPerformance: CategorySalesPoint[]
  bestsellingProducts: TopSellingProduct[]
  lowStockProducts: StockAlertItem[]
  outOfStockProducts: StockAlertItem[]
  slowMovingProducts: SlowMovingProduct[]
  restockRecommendations: RestockRuleRecommendation[]
}

export const insightsService = {
  async getInsights(
    range: DateRangePreset = '30d',
    excludeDemo = true,
  ): Promise<BusinessInsightsResponse> {
    return apiClient.get<BusinessInsightsResponse>(
      `/api/insights?range=${range}&excludeDemo=${excludeDemo ? 'true' : 'false'}`,
    )
  },
}

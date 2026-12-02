import { apiClient } from '@/services/apiClient'
import type { DashboardMetrics, DateRangePreset } from '@/types'

export type DashboardKPIs = DashboardMetrics

export interface RevenueTrendPoint {
  dateKey: string
  label: string
  revenue: number
  profit: number
  transactions: number
}

export interface CategorySalesPoint {
  category: string
  revenue: number
  unitsSold: number
}

export interface TopSellingProduct {
  productId: string
  productName: string
  sku: string
  category: string
  unitsSold: number
  revenue: number
}

export const analyticsService = {
  async getSummary(range: DateRangePreset): Promise<DashboardMetrics> {
    return apiClient.get<DashboardMetrics>(`/api/dashboard/summary?range=${range}`)
  },

  async getRevenueTrend(range: DateRangePreset): Promise<RevenueTrendPoint[]> {
    return apiClient.get<RevenueTrendPoint[]>(`/api/dashboard/revenue?range=${range}`)
  },

  async getSalesByCategory(range: DateRangePreset): Promise<CategorySalesPoint[]> {
    return apiClient.get<CategorySalesPoint[]>(`/api/dashboard/categories?range=${range}`)
  },

  async getTopSellingProducts(
    range: DateRangePreset,
    limit = 5,
  ): Promise<TopSellingProduct[]> {
    return apiClient.get<TopSellingProduct[]>(
      `/api/dashboard/top-products?range=${range}&limit=${limit}`,
    )
  },
}

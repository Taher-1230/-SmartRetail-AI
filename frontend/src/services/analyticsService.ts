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
  async getSummary(range: DateRangePreset, excludeDemo = false): Promise<DashboardMetrics> {
    const q = excludeDemo ? '&excludeDemo=true' : ''
    return apiClient.get<DashboardMetrics>(`/api/dashboard/summary?range=${range}${q}`)
  },

  async getRevenueTrend(range: DateRangePreset, excludeDemo = false): Promise<RevenueTrendPoint[]> {
    const q = excludeDemo ? '&excludeDemo=true' : ''
    return apiClient.get<RevenueTrendPoint[]>(`/api/dashboard/revenue?range=${range}${q}`)
  },

  async getSalesByCategory(range: DateRangePreset, excludeDemo = false): Promise<CategorySalesPoint[]> {
    const q = excludeDemo ? '&excludeDemo=true' : ''
    return apiClient.get<CategorySalesPoint[]>(`/api/dashboard/categories?range=${range}${q}`)
  },

  async getTopSellingProducts(
    range: DateRangePreset,
    limit = 5,
    excludeDemo = false,
  ): Promise<TopSellingProduct[]> {
    const q = excludeDemo ? '&excludeDemo=true' : ''
    return apiClient.get<TopSellingProduct[]>(
      `/api/dashboard/top-products?range=${range}&limit=${limit}${q}`,
    )
  },
}

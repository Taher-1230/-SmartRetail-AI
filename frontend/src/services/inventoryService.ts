import { apiClient } from '@/services/apiClient'
import type { InventoryAdjustment, InventorySummary, Product } from '@/types'

export interface InventoryOverviewResponse {
  summary: InventorySummary
  items: Product[]
}

export interface InventoryAdjustResponse {
  adjustment: InventoryAdjustment
  product: Product
}

export const inventoryService = {
  async getOverview(): Promise<InventoryOverviewResponse> {
    return apiClient.get<InventoryOverviewResponse>('/api/inventory')
  },

  async getLowStock(): Promise<Product[]> {
    return apiClient.get<Product[]>('/api/inventory/low-stock')
  },

  async adjustStock(
    productId: string,
    quantityChange: number,
    reason: string,
  ): Promise<InventoryAdjustResponse> {
    return apiClient.post<InventoryAdjustResponse>('/api/inventory/adjust', {
      productId,
      quantityChange,
      reason: reason.trim(),
    })
  },

  async listMovements(limit = 100): Promise<InventoryAdjustment[]> {
    return apiClient.get<InventoryAdjustment[]>(`/api/inventory/movements?limit=${limit}`)
  },
}

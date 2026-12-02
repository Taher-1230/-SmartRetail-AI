import { apiClient } from '@/services/apiClient'
import type { Purchase, PurchaseCreateInput } from '@/types'

export const purchaseService = {
  async listPurchases(): Promise<Purchase[]> {
    return apiClient.get<Purchase[]>('/api/purchases')
  },

  async createPurchase(input: PurchaseCreateInput): Promise<Purchase> {
    return apiClient.post<Purchase>('/api/purchases', input)
  },

  async confirmPurchase(id: string): Promise<Purchase> {
    return apiClient.post<Purchase>(`/api/purchases/${id}/confirm`)
  },
}

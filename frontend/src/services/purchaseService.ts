import { apiClient } from '@/services/apiClient'
import type { Purchase, PurchaseCreateInput } from '@/types'

export const purchaseService = {
  async listPurchases(): Promise<Purchase[]> {
    return apiClient.get<Purchase[]>('/api/purchases')
  },

  async createPurchase(input: PurchaseCreateInput, key?: string): Promise<Purchase> {
    return apiClient.post<Purchase>('/api/purchases', input, key ? { 'Idempotency-Key': key } : undefined)
  },

  async confirmPurchase(id: string): Promise<Purchase> {
    return apiClient.post<Purchase>(`/api/purchases/${id}/confirm`)
  },
}

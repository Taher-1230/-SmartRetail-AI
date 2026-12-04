import { apiClient } from '@/services/apiClient'

export interface QuantityTier { minimumQuantity: number; unitPrice: string }
export interface ProductPricing {
  mrp: string | null
  wholesalePrice: string | null
  wholesaleMinQuantity: number
  tiers: QuantityTier[]
}
export interface PricingPreview {
  lines: Array<{ productId: string; unitPrice: string; source: 'RETAIL' | 'WHOLESALE' | 'TIER' | 'OVERRIDE' | 'AGREED' }>
  totalAmount: string
  subtotal: string
  discountTotal: string
  taxAmount: string
  taxableAmount: string
  cgstAmount: string
  sgstAmount: string
  igstAmount: string
  belowCost: boolean
}
export const pricingService = {
  get: (productId: string, signal?: AbortSignal) => apiClient.get<ProductPricing>('/api/products/' + productId + '/pricing', signal),
  save: (productId: string, body: ProductPricing) => apiClient.put<ProductPricing>('/api/products/' + productId + '/pricing', body),
  preview: (body: unknown, signal?: AbortSignal) => apiClient.request<PricingPreview>('/api/sales/pricing-preview', { method: 'POST', body, signal }),
}

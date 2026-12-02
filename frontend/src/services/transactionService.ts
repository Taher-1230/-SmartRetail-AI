import { apiClient } from '@/services/apiClient'
import type { CartItem, DateRangePreset, PaymentMethod, Transaction } from '@/types'

export interface CheckoutInput {
  cart: CartItem[]
  extraDiscountAmount: number
  paymentMethod: PaymentMethod
  customerName: string
  customerPhone?: string
  idempotencyKey?: string
}

export interface SaleListResponse {
  items: Transaction[]
  total: number
}

export interface SaleFilters {
  q?: string
  paymentMethod?: string
  range?: DateRangePreset
}

export const transactionService = {
  async checkout(input: CheckoutInput): Promise<Transaction> {
    const headers: Record<string, string> = {}
    if (input.idempotencyKey) {
      headers['Idempotency-Key'] = input.idempotencyKey
    }

    return apiClient.post<Transaction>(
      '/api/sales',
      {
        customerName: input.customerName.trim() || 'Walk-in Customer',
        customerPhone: input.customerPhone?.trim() || undefined,
        paymentMethod: input.paymentMethod,
        extraDiscountAmount: input.extraDiscountAmount,
        idempotencyKey: input.idempotencyKey,
        items: input.cart.map((item) => ({
          productId: item.product.id,
          quantity: item.quantity,
          discountPercent: item.discountPercent,
        })),
      },
      headers,
    )
  },

  async listSales(filters: SaleFilters = {}): Promise<Transaction[]> {
    const params = new URLSearchParams()
    if (filters.q?.trim()) params.set('q', filters.q.trim())
    if (filters.paymentMethod && filters.paymentMethod !== 'all') {
      params.set('paymentMethod', filters.paymentMethod)
    }
    if (filters.range) params.set('range', filters.range)
    const query = params.toString()
    const res = await apiClient.get<SaleListResponse>(`/api/sales${query ? `?${query}` : ''}`)
    return res.items
  },

  async getSale(id: string): Promise<Transaction> {
    return apiClient.get<Transaction>(`/api/sales/${id}`)
  },
}

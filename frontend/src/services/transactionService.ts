import { apiClient } from '@/services/apiClient'
import type {
  CartItem,
  DateRangePreset,
  DiscountMode,
  PaymentMethod,
  TaxSupplyType,
  Transaction,
} from '@/types'

export interface CheckoutInput {
  cart: CartItem[]
  discountMode?: DiscountMode
  extraDiscountAmount: number
  taxSupplyType?: TaxSupplyType
  paymentMethod: PaymentMethod
  cashReceived?: number | null
  customerName: string
  customerPhone?: string
  idempotencyKey?: string
  isDemo?: boolean
}

export interface SaleListResponse {
  items: Transaction[]
  total: number
}

export interface SaleFilters {
  q?: string
  paymentMethod?: string
  range?: DateRangePreset
  excludeDemo?: boolean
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
        discountMode: input.discountMode ?? 'AMOUNT',
        extraDiscountAmount: input.extraDiscountAmount,
        taxSupplyType: input.taxSupplyType ?? 'INTRA_STATE',
        cashReceived: input.paymentMethod === 'Cash' ? input.cashReceived ?? null : null,
        idempotencyKey: input.idempotencyKey,
        isDemo: input.isDemo ?? false,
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
    if (filters.excludeDemo) params.set('excludeDemo', 'true')
    const query = params.toString()
    const res = await apiClient.get<SaleListResponse>(`/api/sales${query ? `?${query}` : ''}`)
    return res.items
  },

  async getSaleById(id: string): Promise<Transaction> {
    return apiClient.get<Transaction>(`/api/sales/${id}`)
  },
}

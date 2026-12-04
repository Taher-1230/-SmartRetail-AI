import { apiClient } from '@/services/apiClient'
import type { RecordedPayment } from '@/services/businessService'
import type { TenderInput, Transaction } from '@/types'

export type OrderStatus = 'DRAFT' | 'CONFIRMED' | 'READY' | 'COMPLETED' | 'CANCELLED'
export interface Order {
  id: string
  quotationReference: string
  orderReference: string | null
  status: OrderStatus
  customer: { name: string; phone: string; address: string; gstin: string | null }
  totalAmount: string
  taxAmount: string
  validThrough: string
  deliveryDate: string | null
  eventDate: string | null
  notes: string
  completedSaleId: string | null
  advanceBalance: string
  remainingAmount: string
  items: Array<{ productId: string; productName: string; sku: string; quantity: number; unitPrice: string; discount: string; taxAmount: string; lineTotal: string; physicalStock: number; availableToSell: number }>
  payments: RecordedPayment[]
  history: Array<{ id: string; event: string; note: string; recordedAt: string }>
}
export interface OrderCreate {
  customerId: string
  validThrough: string
  deliveryDate?: string
  eventDate?: string
  notes: string
  extraDiscountAmount?: string
  taxSupplyType?: 'INTRA_STATE' | 'INTER_STATE'
  pricingApprovalReason?: string
  items: Array<{ productId: string; quantity: number; unitPriceOverride?: string }>
}

const keyHeader = (key: string) => ({ 'Idempotency-Key': key })
export const orderService = {
  list: (q: string, status: string, signal?: AbortSignal) => {
    const params = new URLSearchParams({ q })
    if (status) params.set('status', status)
    return apiClient.get<Order[]>('/api/orders?' + params, signal)
  },
  get: (id: string, signal?: AbortSignal) => apiClient.get<Order>('/api/orders/' + id, signal),
  create: (input: OrderCreate, key: string) => apiClient.post<Order>('/api/orders', input, keyHeader(key)),
  transition: (id: string, action: 'confirm' | 'ready' | 'cancel', input: unknown, key: string) =>
    apiClient.post<Order>('/api/orders/' + id + '/' + action, input, keyHeader(key)),
  advance: (id: string, tender: TenderInput, note: string, key: string) =>
    apiClient.post<Order>('/api/orders/' + id + '/advances', { tender, note }, keyHeader(key)),
  invoice: (id: string, input: unknown, key: string) =>
    apiClient.post<Transaction>('/api/orders/' + id + '/invoice', input, keyHeader(key)),
}

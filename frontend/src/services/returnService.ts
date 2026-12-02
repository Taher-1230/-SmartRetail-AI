import { apiClient } from '@/services/apiClient'
import type { ReturnableSaleLookup, SalesReturn, SalesReturnCreateInput } from '@/types'

export const returnService = {
  async listReturns(excludeDemo = false): Promise<SalesReturn[]> {
    return apiClient.get<SalesReturn[]>(`/api/returns${excludeDemo ? '?excludeDemo=true' : ''}`)
  },

  async lookupByInvoice(invoiceNumber: string): Promise<ReturnableSaleLookup> {
    return apiClient.get<ReturnableSaleLookup>(
      `/api/returns/by-invoice/${encodeURIComponent(invoiceNumber.trim())}`,
    )
  },

  async createReturn(input: SalesReturnCreateInput): Promise<SalesReturn> {
    const headers: Record<string, string> = {}
    if (input.idempotencyKey) {
      headers['Idempotency-Key'] = input.idempotencyKey
    }
    return apiClient.post<SalesReturn>('/api/returns', input, headers)
  },
}

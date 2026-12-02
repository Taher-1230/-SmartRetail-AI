import { apiClient } from '@/services/apiClient'
import type { Purchase, Supplier, SupplierInput } from '@/types'

export const supplierService = {
  async listSuppliers(includeInactive = false): Promise<Supplier[]> {
    return apiClient.get<Supplier[]>(
      `/api/suppliers${includeInactive ? '?includeInactive=true' : ''}`,
    )
  },

  async createSupplier(input: SupplierInput): Promise<Supplier> {
    return apiClient.post<Supplier>('/api/suppliers', input)
  },

  async updateSupplier(id: string, input: Partial<SupplierInput> & { isActive?: boolean }): Promise<Supplier> {
    return apiClient.patch<Supplier>(`/api/suppliers/${id}`, input)
  },

  async listSupplierPurchases(id: string): Promise<Purchase[]> {
    return apiClient.get<Purchase[]>(`/api/suppliers/${id}/purchases`)
  },
}

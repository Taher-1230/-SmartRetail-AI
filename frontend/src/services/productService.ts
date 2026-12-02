import { apiClient } from '@/services/apiClient'
import type { BarcodeSource, Product, ProductInput, ProductUpdateInput } from '@/types'

export interface ProductListResponse {
  items: Product[]
  total: number
}

export interface ProductFilters {
  q?: string
  category?: string
  stockStatus?: string
  includeInactive?: boolean
}

export interface GeneratedBarcodeResponse {
  barcode: string
  barcodeSource: BarcodeSource
}

export const productService = {
  async listProducts(filters: ProductFilters = {}): Promise<Product[]> {
    const params = new URLSearchParams()
    if (filters.q?.trim()) params.set('q', filters.q.trim())
    if (filters.category && filters.category !== 'all') params.set('category', filters.category)
    if (filters.stockStatus && filters.stockStatus !== 'all') {
      params.set('stockStatus', filters.stockStatus)
    }
    if (filters.includeInactive) params.set('includeInactive', 'true')
    const query = params.toString()
    const res = await apiClient.get<ProductListResponse>(
      `/api/products${query ? `?${query}` : ''}`,
    )
    return res.items
  },

  async getByBarcode(barcode: string): Promise<Product> {
    const encoded = encodeURIComponent(barcode.trim())
    return apiClient.get<Product>(`/api/products/barcode/${encoded}`)
  },

  async generateInternalBarcode(): Promise<GeneratedBarcodeResponse> {
    return apiClient.post<GeneratedBarcodeResponse>('/api/products/generate-barcode')
  },

  async createProduct(input: ProductInput): Promise<Product> {
    return apiClient.post<Product>('/api/products', input)
  },

  async updateProduct(id: string, input: ProductUpdateInput): Promise<Product> {
    return apiClient.patch<Product>(`/api/products/${id}`, input)
  },

  async deactivateProduct(id: string): Promise<void> {
    await apiClient.delete(`/api/products/${id}`)
  },
}

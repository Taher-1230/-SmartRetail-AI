import { apiClient } from '@/services/apiClient'
import type { CategoryRecord } from '@/types'

export interface CreateCategoryPayload {
  name: string
  description?: string
}

export const categoryService = {
  async listCategories(): Promise<CategoryRecord[]> {
    return apiClient.get<CategoryRecord[]>('/api/categories')
  },

  async createCategory(payload: CreateCategoryPayload): Promise<CategoryRecord> {
    return apiClient.post<CategoryRecord>('/api/categories', payload)
  },
}

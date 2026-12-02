import { apiClient } from '@/services/apiClient'
import type { StoreSettings, StoreSettingsUpdate } from '@/types'

export const storeSettingsService = {
  async getSettings(): Promise<StoreSettings> {
    return apiClient.get<StoreSettings>('/api/store-settings')
  },

  async updateSettings(input: StoreSettingsUpdate): Promise<StoreSettings> {
    return apiClient.put<StoreSettings>('/api/store-settings', input)
  },
}

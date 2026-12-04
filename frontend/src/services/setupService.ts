import { apiClient } from '@/services/apiClient'
import type { SetupCompleteInput, SetupCompleteResponse, SystemStatus } from '@/types'

export const setupService = {
  async getSystemStatus(): Promise<SystemStatus> {
    return apiClient.get<SystemStatus>('/api/system/status')
  },

  async completeSetup(input: SetupCompleteInput): Promise<SetupCompleteResponse> {
    return apiClient.post<SetupCompleteResponse>('/api/setup/complete', input)
  },
}

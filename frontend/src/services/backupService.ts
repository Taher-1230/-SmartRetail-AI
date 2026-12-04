import { apiClient } from '@/services/apiClient'
import type { BackupListResponse, BackupRecord, BackupVerifyResult } from '@/types'

export const backupService = {
  async listBackups(): Promise<BackupListResponse> {
    return apiClient.get<BackupListResponse>('/api/backups')
  },

  async createBackup(externalDir?: string | null): Promise<BackupRecord> {
    return apiClient.post<BackupRecord>('/api/backups', {
      triggerType: 'MANUAL',
      externalDir: externalDir?.trim() || null,
    })
  },

  async verifyManagedBackup(filename: string): Promise<BackupVerifyResult> {
    return apiClient.post<BackupVerifyResult>('/api/backups/verify', {
      filePath: filename,
    })
  },
}

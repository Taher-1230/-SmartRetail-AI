import { apiClient } from '@/services/apiClient'
import type { User } from '@/types'

export interface LoginResponse {
  user: User
  tokenType: string
}

export interface RecoveryCodeResult {
  message: string
  recoveryCode: string
  warning: string
}

export const authService = {
  async login(email: string, password: string): Promise<User> {
    const res = await apiClient.post<LoginResponse>('/api/auth/login', {
      email: email.trim(),
      password,
    })
    return res.user
  },

  async getMe(): Promise<User> {
    return apiClient.get<User>('/api/auth/me')
  },

  async logout(): Promise<void> {
    await apiClient.post<void>('/api/auth/logout')
  },

  async changePassword(
    currentPassword: string,
    newPassword: string,
    confirmPassword: string,
  ): Promise<{ message: string }> {
    return apiClient.post<{ message: string }>('/api/auth/change-password', {
      currentPassword,
      newPassword,
      confirmPassword,
    })
  },

  async recoverPassword(
    email: string,
    recoveryCode: string,
    newPassword: string,
    confirmPassword: string,
  ): Promise<RecoveryCodeResult> {
    return apiClient.post<RecoveryCodeResult>('/api/auth/recover-password', {
      email: email.trim(),
      recoveryCode: recoveryCode.trim().toUpperCase(),
      newPassword,
      confirmPassword,
    })
  },

  async regenerateRecoveryCode(email: string, password: string): Promise<RecoveryCodeResult> {
    return apiClient.post<RecoveryCodeResult>('/api/auth/regenerate-recovery-code', {
      email: email.trim(),
      password,
    })
  },
}

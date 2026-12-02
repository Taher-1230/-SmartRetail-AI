import { apiClient } from '@/services/apiClient'
import type { User } from '@/types'

export interface LoginResponse {
  user: User
  tokenType: string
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
}

import { apiClient } from '@/services/apiClient'
import type { User, UserRole } from '@/types'

export interface CreateUserPayload {
  name: string
  email: string
  password: string
  role: UserRole
}

export const userService = {
  async listUsers(): Promise<User[]> {
    return apiClient.get<User[]>('/api/users')
  },

  async createUser(payload: CreateUserPayload): Promise<User> {
    return apiClient.post<User>('/api/users', payload)
  },
}

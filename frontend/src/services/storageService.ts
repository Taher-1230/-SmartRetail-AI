import { createInitialAppData } from '@/data/mockData'
import type { AppDataState, DemoUser } from '@/types'

const DATA_STORAGE_KEY = 'smartretail_ai_data_v1'
const AUTH_STORAGE_KEY = 'smartretail_ai_demo_user_v1'

export const storageService = {
  loadAppData(): AppDataState {
    try {
      const raw = window.localStorage.getItem(DATA_STORAGE_KEY)
      if (!raw) {
        const seeded = createInitialAppData()
        window.localStorage.setItem(DATA_STORAGE_KEY, JSON.stringify(seeded))
        return seeded
      }
      const parsed = JSON.parse(raw) as AppDataState
      if (!parsed || !Array.isArray(parsed.products) || !Array.isArray(parsed.transactions)) {
        const seeded = createInitialAppData()
        window.localStorage.setItem(DATA_STORAGE_KEY, JSON.stringify(seeded))
        return seeded
      }
      return parsed
    } catch {
      return createInitialAppData()
    }
  },

  saveAppData(data: AppDataState): void {
    try {
      window.localStorage.setItem(DATA_STORAGE_KEY, JSON.stringify(data))
    } catch {
      // Ignore storage quota errors in demo mode
    }
  },

  resetAppData(): AppDataState {
    const fresh = createInitialAppData()
    this.saveAppData(fresh)
    return fresh
  },

  loadDemoUser(): DemoUser | null {
    try {
      const raw = window.localStorage.getItem(AUTH_STORAGE_KEY)
      if (!raw) return null
      return JSON.parse(raw) as DemoUser
    } catch {
      return null
    }
  },

  saveDemoUser(user: DemoUser | null): void {
    try {
      if (!user) {
        window.localStorage.removeItem(AUTH_STORAGE_KEY)
      } else {
        window.localStorage.setItem(AUTH_STORAGE_KEY, JSON.stringify(user))
      }
    } catch {
      // Ignore storage errors
    }
  },
}

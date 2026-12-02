import type { StoreSettings } from '@/types'

const UI_PREFS_STORAGE_KEY = 'smartretail_ai_ui_prefs_v1'

export const DEFAULT_STORE_SETTINGS: StoreSettings = {
  storeName: 'Shree Ganesh Emporium & Bags',
  ownerName: 'Rajesh Sharma',
  gstin: '27AABCS1429B1Z5',
  address: 'Shop 14, Linking Road Market, Bandra West',
  city: 'Mumbai, Maharashtra 400050',
  phone: '+91 98204 51290',
  email: 'contact@shreeganeshemporium.in',
  defaultReorderThreshold: 8,
  gstRatePercent: 12,
}

/**
 * Persists non-sensitive UI & receipt display preferences only.
 * Products, sales, inventory, and auth sessions are stored exclusively on the backend.
 */
export const storageService = {
  loadStorePreferences(): StoreSettings {
    try {
      const raw = window.localStorage.getItem(UI_PREFS_STORAGE_KEY)
      if (!raw) return DEFAULT_STORE_SETTINGS
      const parsed = JSON.parse(raw) as Partial<StoreSettings>
      return { ...DEFAULT_STORE_SETTINGS, ...parsed }
    } catch {
      return DEFAULT_STORE_SETTINGS
    }
  },

  saveStorePreferences(settings: StoreSettings): void {
    try {
      window.localStorage.setItem(UI_PREFS_STORAGE_KEY, JSON.stringify(settings))
    } catch {
      // Ignore storage quota errors
    }
  },
}

import type { StoreSettings } from '@/types'

const UI_PREFS_STORAGE_KEY = 'smartretail_ai_ui_flags_v2'

/**
 * Neutral default store settings before backend hydration.
 * Store settings are persisted in the backend database (`store_settings`), never in localStorage.
 * Unverified store contact details, GSTIN, and return policy remain intentionally blank.
 */
export const DEFAULT_STORE_SETTINGS: StoreSettings = {
  storeName: 'Janta Creation',
  ownerName: '',
  logoDataUrl: null,
  address: '',
  cityStatePin: '',
  stateName: '',
  phone: '',
  email: '',
  isGstRegistered: false,
  gstin: null,
  storeStateCode: '',
  invoicePrefix: 'JC',
  currencyCode: 'INR',
  currencySymbol: '₹',
  taxPricingMode: 'EXCLUSIVE',
  defaultTaxRate: 0,
  defaultPrinterFormat: '80MM',
  defaultBarcodeSize: '40x25',
  defaultReorderThreshold: 5,
  invoiceFooter: '',
  returnPolicy: '',
  setupCompleted: false,
  setupMode: 'PRODUCTION',
  autoBackupEnabled: true,
  backupRetentionCount: 14,
  customBackupDir: null,
  lastBackupAt: null,
}

export interface UiFlags {
  scannerSoundEnabled: boolean
}

const DEFAULT_UI_FLAGS: UiFlags = {
  scannerSoundEnabled: true,
}

export const storageService = {
  loadUiFlags(): UiFlags {
    try {
      const raw = window.localStorage.getItem(UI_PREFS_STORAGE_KEY)
      if (!raw) return DEFAULT_UI_FLAGS
      const parsed = JSON.parse(raw) as Partial<UiFlags>
      return { ...DEFAULT_UI_FLAGS, ...parsed }
    } catch {
      return DEFAULT_UI_FLAGS
    }
  },

  saveUiFlags(flags: UiFlags): void {
    try {
      window.localStorage.setItem(UI_PREFS_STORAGE_KEY, JSON.stringify(flags))
    } catch {
      // Ignore storage quota errors
    }
  },

  // Backward-compatible non-business accessor returning neutral defaults if called in tests
  loadStorePreferences(): StoreSettings {
    return DEFAULT_STORE_SETTINGS
  },

  saveStorePreferences(_settings: StoreSettings): void {
    // Store settings are now saved exclusively to the backend database via storeSettingsService
  },
}

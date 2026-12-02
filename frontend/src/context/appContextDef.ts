import { createContext } from 'react'
import type { CheckoutInput } from '@/services/transactionService'
import type {
  CategoryRecord,
  InventoryAdjustment,
  InventorySummary,
  Product,
  ProductInput,
  ProductUpdateInput,
  StoreSettings,
  StoreSettingsUpdate,
  Transaction,
  User,
} from '@/types'

export interface ActionResult<T = undefined> {
  ok: boolean
  error?: string
  data?: T
}

export interface AppContextValue {
  user: User | null
  isBootstrapping: boolean
  isLoadingData: boolean
  dataError: string | null
  categories: CategoryRecord[]
  products: Product[]
  transactions: Transaction[]
  stockAdjustments: InventoryAdjustment[]
  inventorySummary: InventorySummary
  settings: StoreSettings
  globalSearch: string
  setGlobalSearch: (query: string) => void
  signIn: (email: string, password: string) => Promise<ActionResult<User>>
  signOut: () => Promise<void>
  refreshAll: () => Promise<void>
  addCategory: (name: string, description?: string) => Promise<ActionResult<CategoryRecord>>
  addProduct: (input: ProductInput) => Promise<ActionResult<Product>>
  editProduct: (id: string, input: ProductUpdateInput) => Promise<ActionResult<Product>>
  removeProduct: (id: string) => Promise<ActionResult>
  adjustProductStock: (
    productId: string,
    quantityChange: number,
    reason: string,
  ) => Promise<ActionResult<InventoryAdjustment>>
  completeCheckout: (input: CheckoutInput) => Promise<ActionResult<Transaction>>
  saveStoreSettings: (input: StoreSettingsUpdate) => Promise<ActionResult<StoreSettings>>
  updateSettings: (next: StoreSettings) => void
}

export const AppContext = createContext<AppContextValue | null>(null)

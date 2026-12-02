import { createContext } from 'react'
import type { CheckoutInput } from '@/services/transactionService'
import type {
  AppDataState,
  DemoUser,
  Product,
  ProductInput,
  StockAdjustment,
  StoreSettings,
  Transaction,
} from '@/types'

export interface ActionResult<T = undefined> {
  ok: boolean
  error?: string
  data?: T
}

export interface AppContextValue {
  user: DemoUser | null
  products: Product[]
  transactions: Transaction[]
  stockAdjustments: StockAdjustment[]
  settings: StoreSettings
  globalSearch: string
  setGlobalSearch: (query: string) => void
  signInDemo: (email: string, role?: DemoUser['role']) => void
  signOut: () => void
  addProduct: (input: ProductInput) => ActionResult<Product>
  editProduct: (id: string, input: ProductInput) => ActionResult<Product>
  removeProduct: (id: string) => ActionResult
  adjustProductStock: (
    productId: string,
    quantityChange: number,
    reason: string,
  ) => ActionResult<StockAdjustment>
  completeCheckout: (
    input: Omit<CheckoutInput, 'cashierName' | 'gstRatePercent'>,
  ) => ActionResult<Transaction>
  updateSettings: (next: StoreSettings) => void
  resetDemoData: () => AppDataState
}

export const AppContext = createContext<AppContextValue | null>(null)

import { useCallback, useRef, useState, type ReactNode } from 'react'
import { AppContext, type ActionResult } from '@/context/appContextDef'
import { authService } from '@/services/authService'
import { inventoryService } from '@/services/inventoryService'
import { productService } from '@/services/productService'
import { storageService } from '@/services/storageService'
import { transactionService, type CheckoutInput } from '@/services/transactionService'
import type {
  AppDataState,
  DemoUser,
  Product,
  ProductInput,
  StockAdjustment,
  StoreSettings,
  Transaction,
} from '@/types'

export function AppProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<DemoUser | null>(() => storageService.loadDemoUser())
  const [appData, setAppData] = useState<AppDataState>(() => storageService.loadAppData())
  const latestDataRef = useRef<AppDataState>(appData)
  const [globalSearch, setGlobalSearch] = useState('')

  const commitAppData = useCallback((updater: (prev: AppDataState) => AppDataState) => {
    const next = updater(latestDataRef.current)
    latestDataRef.current = next
    storageService.saveAppData(next)
    setAppData(next)
    return next
  }, [])

  const signInDemo = useCallback((email: string, role?: DemoUser['role']) => {
    const demoUser = authService.signInDemo(email, role)
    storageService.saveDemoUser(demoUser)
    setUser(demoUser)
  }, [])

  const signOut = useCallback(() => {
    storageService.saveDemoUser(null)
    setUser(null)
  }, [])

  const addProduct = useCallback(
    (input: ProductInput): ActionResult<Product> => {
      const current = latestDataRef.current
      const result = productService.createProduct(current.products, input)
      if (result.error) {
        return { ok: false, error: result.error }
      }
      commitAppData((prev) => ({
        ...prev,
        products: result.products,
      }))
      return { ok: true, data: result.product }
    },
    [commitAppData],
  )

  const editProduct = useCallback(
    (id: string, input: ProductInput): ActionResult<Product> => {
      const current = latestDataRef.current
      const result = productService.updateProduct(current.products, id, input)
      if (result.error) {
        return { ok: false, error: result.error }
      }
      commitAppData((prev) => ({
        ...prev,
        products: result.products,
      }))
      return { ok: true, data: result.product }
    },
    [commitAppData],
  )

  const removeProduct = useCallback(
    (id: string): ActionResult => {
      commitAppData((prev) => ({
        ...prev,
        products: productService.deleteProduct(prev.products, id),
      }))
      return { ok: true }
    },
    [commitAppData],
  )

  const adjustProductStock = useCallback(
    (
      productId: string,
      quantityChange: number,
      reason: string,
    ): ActionResult<StockAdjustment> => {
      const current = latestDataRef.current
      const actor = user?.name ?? current.settings.ownerName
      const result = inventoryService.adjustStock(
        current.products,
        productId,
        quantityChange,
        reason,
        actor,
      )
      if (result.error || !result.adjustment) {
        return { ok: false, error: result.error ?? 'Failed to adjust stock.' }
      }

      const adjustment = result.adjustment
      commitAppData((prev) => ({
        ...prev,
        products: result.products,
        stockAdjustments: [adjustment, ...prev.stockAdjustments],
      }))

      return { ok: true, data: adjustment }
    },
    [commitAppData, user?.name],
  )

  const completeCheckout = useCallback(
    (
      input: Omit<CheckoutInput, 'cashierName' | 'gstRatePercent'>,
    ): ActionResult<Transaction> => {
      const current = latestDataRef.current
      const cashierName = user?.name ?? current.settings.ownerName
      const result = transactionService.processCheckout(
        current.products,
        current.transactions,
        {
          ...input,
          cashierName,
          gstRatePercent: current.settings.gstRatePercent,
        },
      )

      if (result.error || !result.transaction) {
        return { ok: false, error: result.error ?? 'Checkout failed.' }
      }

      const createdTxn = result.transaction
      commitAppData((prev) => ({
        ...prev,
        products: result.updatedProducts,
        transactions: [createdTxn, ...prev.transactions],
      }))

      return { ok: true, data: createdTxn }
    },
    [commitAppData, user?.name],
  )

  const updateSettings = useCallback(
    (next: StoreSettings) => {
      commitAppData((prev) => ({
        ...prev,
        settings: next,
      }))
    },
    [commitAppData],
  )

  const resetDemoData = useCallback(() => {
    const fresh = storageService.resetAppData()
    latestDataRef.current = fresh
    setAppData(fresh)
    return fresh
  }, [])

  return (
    <AppContext.Provider
      value={{
        user,
        products: appData.products,
        transactions: appData.transactions,
        stockAdjustments: appData.stockAdjustments,
        settings: appData.settings,
        globalSearch,
        setGlobalSearch,
        signInDemo,
        signOut,
        addProduct,
        editProduct,
        removeProduct,
        adjustProductStock,
        completeCheckout,
        updateSettings,
        resetDemoData,
      }}
    >
      {children}
    </AppContext.Provider>
  )
}

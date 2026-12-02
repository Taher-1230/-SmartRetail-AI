import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import { AppContext, type ActionResult } from '@/context/appContextDef'
import { useToast } from '@/hooks/useToast'
import { ApiClientError, setUnauthorizedHandler } from '@/services/apiClient'
import { authService } from '@/services/authService'
import { categoryService } from '@/services/categoryService'
import { inventoryService } from '@/services/inventoryService'
import { productService } from '@/services/productService'
import { DEFAULT_STORE_SETTINGS } from '@/services/storageService'
import { storeSettingsService } from '@/services/storeSettingsService'
import { transactionService, type CheckoutInput } from '@/services/transactionService'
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

const EMPTY_INVENTORY_SUMMARY: InventorySummary = {
  totalUnits: 0,
  costValue: 0,
  retailValue: 0,
  lowStockCount: 0,
  outOfStockCount: 0,
  healthyStockCount: 0,
}

function extractErrorMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiClientError) return err.message
  if (err instanceof Error && err.message) return err.message
  return fallback
}

export function AppProvider({ children }: { children: ReactNode }) {
  const { showToast } = useToast()

  const [user, setUser] = useState<User | null>(null)
  const [isBootstrapping, setIsBootstrapping] = useState(true)
  const [isLoadingData, setIsLoadingData] = useState(false)
  const [dataError, setDataError] = useState<string | null>(null)

  const [categories, setCategories] = useState<CategoryRecord[]>([])
  const [products, setProducts] = useState<Product[]>([])
  const [transactions, setTransactions] = useState<Transaction[]>([])
  const [stockAdjustments, setStockAdjustments] = useState<InventoryAdjustment[]>([])
  const [inventorySummary, setInventorySummary] =
    useState<InventorySummary>(EMPTY_INVENTORY_SUMMARY)
  const [settings, setSettings] = useState<StoreSettings>(DEFAULT_STORE_SETTINGS)
  const [globalSearch, setGlobalSearch] = useState('')

  const mountedRef = useRef(true)
  useEffect(() => {
    mountedRef.current = true
    return () => {
      mountedRef.current = false
    }
  }, [])

  const clearDomainState = useCallback(() => {
    setCategories([])
    setProducts([])
    setTransactions([])
    setStockAdjustments([])
    setInventorySummary(EMPTY_INVENTORY_SUMMARY)
    setSettings(DEFAULT_STORE_SETTINGS)
    setDataError(null)
  }, [])

  const refreshAll = useCallback(async () => {
    setIsLoadingData(true)
    setDataError(null)
    try {
      const [catList, invOverview, salesList, movementsList, storeCfg] = await Promise.all([
        categoryService.listCategories(),
        inventoryService.getOverview(),
        transactionService.listSales({ range: 'all' }),
        inventoryService.listMovements(150),
        storeSettingsService.getSettings().catch(() => DEFAULT_STORE_SETTINGS),
      ])
      if (!mountedRef.current) return
      setCategories(catList)
      setProducts(invOverview.items)
      setInventorySummary(invOverview.summary)
      setTransactions(salesList)
      setStockAdjustments(movementsList)
      setSettings(storeCfg)
    } catch (err) {
      if (!mountedRef.current) return
      setDataError(extractErrorMessage(err, 'Failed to load store data from the server.'))
    } finally {
      if (mountedRef.current) {
        setIsLoadingData(false)
      }
    }
  }, [])

  useEffect(() => {
    setUnauthorizedHandler(() => {
      if (!mountedRef.current) return
      setUser((prev) => {
        if (prev !== null) {
          showToast({
            variant: 'error',
            title: 'Session expired',
            description: 'Please sign in again to continue.',
          })
        }
        return null
      })
      clearDomainState()
    })
    return () => setUnauthorizedHandler(null)
  }, [clearDomainState, showToast])

  useEffect(() => {
    let active = true
    ;(async () => {
      try {
        const me = await authService.getMe()
        if (!active) return
        setUser(me)
        await refreshAll()
      } catch {
        if (!active) return
        setUser(null)
      } finally {
        if (active) {
          setIsBootstrapping(false)
        }
      }
    })()
    return () => {
      active = false
    }
  }, [refreshAll])

  const signIn = useCallback(
    async (email: string, password: string): Promise<ActionResult<User>> => {
      try {
        const loggedInUser = await authService.login(email, password)
        setUser(loggedInUser)
        await refreshAll()
        return { ok: true, data: loggedInUser }
      } catch (err) {
        return { ok: false, error: extractErrorMessage(err, 'Invalid email or password.') }
      }
    },
    [refreshAll],
  )

  const signOut = useCallback(async () => {
    try {
      await authService.logout()
    } catch {
      // Clear local session state even if network call fails
    } finally {
      setUser(null)
      clearDomainState()
    }
  }, [clearDomainState])

  const addCategory = useCallback(
    async (name: string, description?: string): Promise<ActionResult<CategoryRecord>> => {
      try {
        const created = await categoryService.createCategory({ name, description })
        await refreshAll()
        return { ok: true, data: created }
      } catch (err) {
        return { ok: false, error: extractErrorMessage(err, 'Could not create category.') }
      }
    },
    [refreshAll],
  )

  const addProduct = useCallback(
    async (input: ProductInput): Promise<ActionResult<Product>> => {
      try {
        const created = await productService.createProduct(input)
        await refreshAll()
        return { ok: true, data: created }
      } catch (err) {
        return { ok: false, error: extractErrorMessage(err, 'Could not create product.') }
      }
    },
    [refreshAll],
  )

  const editProduct = useCallback(
    async (id: string, input: ProductUpdateInput): Promise<ActionResult<Product>> => {
      try {
        const updated = await productService.updateProduct(id, input)
        await refreshAll()
        return { ok: true, data: updated }
      } catch (err) {
        return { ok: false, error: extractErrorMessage(err, 'Could not update product.') }
      }
    },
    [refreshAll],
  )

  const removeProduct = useCallback(
    async (id: string): Promise<ActionResult> => {
      try {
        await productService.deactivateProduct(id)
        await refreshAll()
        return { ok: true }
      } catch (err) {
        return { ok: false, error: extractErrorMessage(err, 'Could not deactivate product.') }
      }
    },
    [refreshAll],
  )

  const adjustProductStock = useCallback(
    async (
      productId: string,
      quantityChange: number,
      reason: string,
    ): Promise<ActionResult<InventoryAdjustment>> => {
      try {
        const res = await inventoryService.adjustStock(productId, quantityChange, reason)
        await refreshAll()
        return { ok: true, data: res.adjustment }
      } catch (err) {
        return { ok: false, error: extractErrorMessage(err, 'Failed to adjust stock.') }
      }
    },
    [refreshAll],
  )

  const completeCheckout = useCallback(
    async (input: CheckoutInput): Promise<ActionResult<Transaction>> => {
      try {
        const sale = await transactionService.checkout(input)
        await refreshAll()
        return { ok: true, data: sale }
      } catch (err) {
        return { ok: false, error: extractErrorMessage(err, 'Checkout failed.') }
      }
    },
    [refreshAll],
  )

  const saveStoreSettings = useCallback(
    async (input: StoreSettingsUpdate): Promise<ActionResult<StoreSettings>> => {
      try {
        const saved = await storeSettingsService.updateSettings(input)
        setSettings(saved)
        return { ok: true, data: saved }
      } catch (err) {
        return { ok: false, error: extractErrorMessage(err, 'Could not save store settings.') }
      }
    },
    [],
  )

  const updateSettings = useCallback((next: StoreSettings) => {
    setSettings(next)
  }, [])

  return (
    <AppContext.Provider
      value={{
        user,
        isBootstrapping,
        isLoadingData,
        dataError,
        categories,
        products,
        transactions,
        stockAdjustments,
        inventorySummary,
        settings,
        globalSearch,
        setGlobalSearch,
        signIn,
        signOut,
        refreshAll,
        addCategory,
        addProduct,
        editProduct,
        removeProduct,
        adjustProductStock,
        completeCheckout,
        saveStoreSettings,
        updateSettings,
      }}
    >
      {children}
    </AppContext.Provider>
  )
}

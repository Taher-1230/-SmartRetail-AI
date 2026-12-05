import { useEffect, useMemo, useRef, useState } from 'react'
import {
  Banknote,
  Barcode,
  CreditCard,
  Loader2,
  Minus,
  Plus,
  Search,
  ShoppingBag,
  Smartphone,
  Trash2,
  Volume2,
  VolumeX,
} from 'lucide-react'
import { InvoicePrintModal } from '@/components/pos/InvoicePrintModal'
import { ConfirmDialog } from '@/components/shared/ConfirmDialog'
import { EmptyState } from '@/components/shared/EmptyState'
import { PageHeader } from '@/components/shared/PageHeader'
import { StockStatusBadge } from '@/components/shared/StockStatusBadge'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Input, Label } from '@/components/ui/input'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { Switch } from '@/components/ui/switch'
import { CustomerPicker } from '@/components/business/CustomerPicker'
import { useApp } from '@/hooks/useApp'
import { useToast } from '@/hooks/useToast'
import { ApiClientError } from '@/services/apiClient'
import type { Customer } from '@/services/businessService'
import { productService } from '@/services/productService'
import { pricingService, type PricingPreview } from '@/services/pricingService'
import { storageService } from '@/services/storageService'
import type {
  CartItem,
  DiscountMode,
  PaymentMethod,
  Product,
  TaxSupplyType,
  TenderInput,
  Transaction,
} from '@/types'
import { getStockStatus } from '@/utils/calculations'
import { businessToday, formatINR } from '@/utils/formatters'
import { computePosPreviewTotals } from '@/utils/posCalculations'
import { playScannerFeedback } from '@/utils/scannerAudio'

const PAYMENT_OPTIONS: Array<{
  method: PaymentMethod
  label: string
  icon: typeof Banknote
}> = [
  { method: 'UPI', label: 'UPI (Recorded)', icon: Smartphone },
  { method: 'Card', label: 'Card (Recorded)', icon: CreditCard },
  { method: 'Cash', label: 'Cash (Recorded)', icon: Banknote },
  { method: 'BankTransfer', label: 'Bank transfer', icon: Banknote },
]

const sellable = (product: Product) => product.availableToSell ?? product.stockQuantity

function createIdempotencyKey(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return `pos-${crypto.randomUUID()}`
  }
  return `pos-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`
}

export function PointOfSalePage() {
  const { user, categories, products, settings, completeCheckout } = useApp()
  const { showToast } = useToast()
  const isAdmin = user?.role === 'admin'

  const barcodeInputRef = useRef<HTMLInputElement | null>(null)
  const searchInputRef = useRef<HTMLInputElement | null>(null)
  const discountInputRef = useRef<HTMLInputElement | null>(null)
  const idempotencyKeyRef = useRef<string>(createIdempotencyKey())

  const [barcodeInput, setBarcodeInput] = useState('')
  const [lookingUpBarcode, setLookingUpBarcode] = useState(false)
  const [scannerSound, setScannerSound] = useState(() => storageService.loadUiFlags().scannerSoundEnabled)
  const [searchQuery, setSearchQuery] = useState('')
  const [categoryFilter, setCategoryFilter] = useState<string>('all')
  const [hideOutOfStock, setHideOutOfStock] = useState(false)
  const [cart, setCart] = useState<CartItem[]>([])
  const [discountMode, setDiscountMode] = useState<DiscountMode>('AMOUNT')
  const [extraDiscount, setExtraDiscount] = useState('0')
  const [taxSupplyType, setTaxSupplyType] = useState<TaxSupplyType>('INTRA_STATE')
  const [customerName, setCustomerName] = useState('')
  const [customerPhone, setCustomerPhone] = useState('')
  const [customer, setCustomer] = useState<Customer | null>(null)
  const [customerPicker, setCustomerPicker] = useState(false)
  const [splitPayment, setSplitPayment] = useState(false)
  const [tenderAmounts, setTenderAmounts] = useState<Partial<Record<PaymentMethod, string>>>({})
  const [paymentDueDate, setPaymentDueDate] = useState('')
  const [approvalReason, setApprovalReason] = useState('')
  const [pricingOpen, setPricingOpen] = useState(false)
  const [priceReason, setPriceReason] = useState('')
  const [overrides, setOverrides] = useState<Record<string, string>>({})
  const [priceResult, setPriceResult] = useState<{ request: string; result?: PricingPreview; error?: string } | null>(null)
  const [paymentMethod, setPaymentMethod] = useState<PaymentMethod>('UPI')
  const [cashReceivedInput, setCashReceivedInput] = useState('')
  const [isDemoTransaction, setIsDemoTransaction] = useState(false)
  const [checkoutError, setCheckoutError] = useState('')
  const [isCheckingOut, setIsCheckingOut] = useState(false)
  const [clearCartOpen, setClearCartOpen] = useState(false)
  const [checkoutConfirmOpen, setCheckoutConfirmOpen] = useState(false)
  const [receiptTxn, setReceiptTxn] = useState<Transaction | null>(null)

  const resetIdempotencyKey = () => {
    idempotencyKeyRef.current = createIdempotencyKey()
  }

  const toggleScannerSound = () => {
    setScannerSound((prev) => {
      const next = !prev
      storageService.saveUiFlags({ scannerSoundEnabled: next })
      return next
    })
  }

  const filteredProducts = useMemo(() => {
    const q = searchQuery.trim().toLowerCase()
    return products
      .filter((p) => {
        if (hideOutOfStock && sellable(p) <= 0) return false
        const matchesCategory = categoryFilter === 'all' || p.category === categoryFilter
        const matchesSearch =
          !q ||
          p.name.toLowerCase().includes(q) ||
          p.sku.toLowerCase().includes(q) ||
          p.barcode.toLowerCase().includes(q) ||
          p.brand.toLowerCase().includes(q)
        return matchesCategory && matchesSearch
      })
      .sort((a, b) => {
        const aInStock = sellable(a) > 0 ? 0 : 1
        const bInStock = sellable(b) > 0 ? 0 : 1
        if (aInStock !== bInStock) return aInStock - bInStock
        return a.name.localeCompare(b.name)
      })
  }, [products, searchQuery, categoryFilter, hideOutOfStock])

  const addProductToCart = (product: Product, fromScanner = false): boolean => {
    setCheckoutError('')
    if (sellable(product) <= 0) {
      playScannerFeedback('error', scannerSound)
      showToast({
        variant: 'error',
        title: 'Out of stock',
        description: `${product.name} has 0 units available.`,
      })
      return false
    }

    let exceededStock = false
    resetIdempotencyKey()
    setCart((prev) => {
      const existing = prev.find((item) => item.product.id === product.id)
      if (existing) {
        if (existing.quantity + 1 > sellable(product)) {
          exceededStock = true
          return prev
        }
        return prev.map((item) =>
          item.product.id === product.id
            ? { ...item, product, quantity: item.quantity + 1 }
            : item,
        )
      }
      return [...prev, { product, quantity: 1, discountPercent: 0 }]
    })

    if (exceededStock) {
      playScannerFeedback('error', scannerSound)
      showToast({
        variant: 'error',
        title: 'Stock limit reached',
        description: `Only ${sellable(product)} units of ${product.name} are available.`,
      })
      return false
    }

    if (fromScanner) {
      playScannerFeedback('success', scannerSound)
    }
    return true
  }

  const handleBarcodeLookup = async (e: React.FormEvent) => {
    e.preventDefault()
    const trimmed = barcodeInput.trim()
    if (!trimmed) return

    // Clear input & refocus immediately so rapid keyboard-wedge scanner bursts are never lost
    setBarcodeInput('')
    barcodeInputRef.current?.focus()

    // Instant in-memory match first for zero-latency repeated scans
    const upper = trimmed.toUpperCase()
    const localMatch = products.find(
      (p) =>
        p.isActive &&
        (p.barcode.toUpperCase() === upper || p.sku.toUpperCase() === upper),
    )
    if (localMatch) {
      addProductToCart(localMatch, true)
      return
    }

    if (lookingUpBarcode) return
    setLookingUpBarcode(true)
    try {
      const found = await productService.getByBarcode(trimmed)
      addProductToCart(found, true)
    } catch (err) {
      playScannerFeedback('error', scannerSound)
      const msg =
        err instanceof ApiClientError
          ? err.message
          : `No active product matched barcode or SKU "${trimmed}".`
      showToast({
        variant: 'error',
        title: 'Barcode lookup failed',
        description: msg,
      })
    } finally {
      setLookingUpBarcode(false)
      barcodeInputRef.current?.focus()
    }
  }

  const updateCartQuantity = (productId: string, nextQty: number) => {
    setCheckoutError('')
    resetIdempotencyKey()
    if (nextQty <= 0) {
      setCart((prev) => prev.filter((item) => item.product.id !== productId))
      setOverrides((prev) => {
        if (!(productId in prev)) return prev
        const next = { ...prev }
        delete next[productId]
        return next
      })
      return
    }
    const liveProduct = products.find((p) => p.id === productId)
    const maxAllowed = liveProduct ? sellable(liveProduct) : 0
    if (nextQty > maxAllowed) {
      setCheckoutError(
        `Cannot exceed available stock (${maxAllowed} units) for ${liveProduct?.name ?? 'item'}.`,
      )
      return
    }
    setCart((prev) =>
      prev.map((item) =>
        item.product.id === productId ? { ...item, quantity: nextQty } : item,
      ),
    )
  }

  const updateItemDiscount = (productId: string, pct: number) => {
    resetIdempotencyKey()
    const safePct = Math.max(0, Math.min(50, Number.isNaN(pct) ? 0 : pct))
    setCart((prev) =>
      prev.map((item) =>
        item.product.id === productId ? { ...item, discountPercent: safePct } : item,
      ),
    )
  }

  const needsPreview = cart.length > 0 && (customer?.customerType === 'WHOLESALE' || pricingOpen)
  const previewRequest = needsPreview ? JSON.stringify({
    customerId: customer?.id, discountMode, extraDiscountAmount: Number(extraDiscount) || 0, taxSupplyType,
    pricingApprovalReason: priceReason.trim() || undefined,
    items: cart.map((item) => ({ productId: item.product.id, quantity: item.quantity,
      discountPercent: item.discountPercent, unitPriceOverride: pricingOpen ? overrides[item.product.id] || undefined : undefined })),
  }) : ''

  useEffect(() => {
    if (!previewRequest) return
    const request = new AbortController()
    const timer = window.setTimeout(() => {
      void pricingService.preview(JSON.parse(previewRequest), request.signal).then(
        (result) => { if (!request.signal.aborted) setPriceResult({ request: previewRequest, result }) },
        (cause: unknown) => {
          if (!request.signal.aborted) setPriceResult({ request: previewRequest, error: cause instanceof Error ? cause.message : 'Unable to verify the prices.' })
        },
      )
    }, 150)
    return () => { request.abort(); window.clearTimeout(timer) }
  }, [previewRequest])

  const serverPrice = priceResult?.request === previewRequest ? priceResult.result : undefined
  const priceError = needsPreview && !serverPrice ? (priceResult?.request === previewRequest ? priceResult.error ?? '' : 'Checking current prices…') : ''
  const missingCostApproval = serverPrice?.belowCost && (!isAdmin || !priceReason.trim()) ? 'A below-cost line requires an administrator’s approval reason.' : ''
  const displayedCart = useMemo(() => serverPrice ? cart.map((item) => {
    const line = serverPrice.lines.find((candidate) => candidate.productId === item.product.id)
    return line ? { ...item, product: { ...item.product, sellingPrice: Number(line.unitPrice) } } : item
  }) : cart, [cart, serverPrice])

  const localTotals = useMemo(
    () =>
      computePosPreviewTotals(
        displayedCart,
        settings,
        discountMode,
        extraDiscount,
        taxSupplyType,
      ),
    [displayedCart, settings, discountMode, extraDiscount, taxSupplyType],
  )

  const totals = serverPrice ? {
    ...localTotals, subtotal: Number(serverPrice.subtotal), discountTotal: Number(serverPrice.discountTotal),
    taxAmount: Number(serverPrice.taxAmount), taxableAmount: Number(serverPrice.taxableAmount),
    cgstAmount: Number(serverPrice.cgstAmount), sgstAmount: Number(serverPrice.sgstAmount), igstAmount: Number(serverPrice.igstAmount),
    grandTotal: Number(serverPrice.totalAmount), discountError: '',
  } : localTotals

  const cashTendered = useMemo(() => {
    if (splitPayment || paymentMethod !== 'Cash' || cashReceivedInput.trim() === '') return null
    const parsed = Number(cashReceivedInput)
    return Number.isFinite(parsed) && parsed >= 0 ? parsed : null
  }, [paymentMethod, cashReceivedInput, splitPayment])

  const cashShortfall =
    paymentMethod === 'Cash' &&
    cashTendered !== null &&
    cashTendered < totals.grandTotal

  const changeDue =
    paymentMethod === 'Cash' && cashTendered !== null && cashTendered >= totals.grandTotal
      ? Number((cashTendered - totals.grandTotal).toFixed(2))
      : 0

  const splitTenders: TenderInput[] = PAYMENT_OPTIONS.flatMap(({ method }) => {
    const amount = tenderAmounts[method]
    return amount && Number(amount) > 0 ? [{ method, amount }] : []
  })
  const splitPaid = splitTenders.reduce((sum, tender) => sum + Math.round(Number(tender.amount) * 100), 0)
  const splitOutstanding = Math.round(totals.grandTotal * 100) - splitPaid
  const splitError = !splitPayment ? '' : splitOutstanding < 0 ? 'Payments exceed the bill total.' :
    splitOutstanding > 0 && !customer ? 'Select a customer to record Udhaar.' : ''

  const hasStockConflict = cart.some((item) => {
    const live = products.find((p) => p.id === item.product.id)
    return !live || item.quantity > sellable(live)
  })

  // Safe POS keyboard shortcuts (F2/F4/F8/F9/Escape) without intercepting normal typing
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'F2') {
        e.preventDefault()
        barcodeInputRef.current?.focus()
      } else if (e.key === 'F4') {
        e.preventDefault()
        searchInputRef.current?.focus()
      } else if (e.key === 'F8') {
        e.preventDefault()
        discountInputRef.current?.focus()
      } else if (e.key === 'F9') {
        if (cart.length > 0 && !hasStockConflict && !totals.discountError && !cashShortfall && !splitError && !priceError && !missingCostApproval && !isCheckingOut) {
          e.preventDefault()
          setCheckoutConfirmOpen(true)
        }
      } else if (e.key === 'Escape') {
        setClearCartOpen(false)
        setCheckoutConfirmOpen(false)
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [cart.length, hasStockConflict, totals.discountError, cashShortfall, splitError, priceError, missingCostApproval, isCheckingOut])

  const executeCheckout = async () => {
    if (isCheckingOut) return
    if (totals.discountError || splitError || priceError || missingCostApproval) {
      setCheckoutError(totals.discountError || splitError || priceError || missingCostApproval)
      setCheckoutConfirmOpen(false)
      return
    }
    if (cashShortfall) {
      setCheckoutError('Cash received is less than the grand total.')
      setCheckoutConfirmOpen(false)
      return
    }

    setCheckoutError('')
    setCheckoutConfirmOpen(false)
    setIsCheckingOut(true)

    const res = await completeCheckout({
      cart,
      discountMode,
      extraDiscountAmount: Number(extraDiscount) || 0,
      taxSupplyType,
      paymentMethod,
      cashReceived: cashTendered,
      customerId: customer?.id,
      payments: splitPayment ? splitTenders : undefined,
      paymentDueDate: splitPayment ? paymentDueDate || undefined : undefined,
      creditOverrideReason: splitPayment ? approvalReason || undefined : undefined,
      pricingApprovalReason: priceReason || undefined,
      expectedTotal: serverPrice?.totalAmount,
      priceOverrides: pricingOpen ? overrides : undefined,
      customerName: customerName.trim() || 'Walk-in Customer',
      customerPhone: customerPhone.trim() || undefined,
      idempotencyKey: idempotencyKeyRef.current,
      isDemo: isAdmin ? isDemoTransaction : false,
    })
    setIsCheckingOut(false)

    if (!res.ok || !res.data) {
      setCheckoutError(res.error ?? 'Could not complete checkout.')
      showToast({
        variant: 'error',
        title: 'Checkout blocked',
        description: res.error ?? 'Check cart quantities against available inventory.',
      })
      return
    }

    setCart([])
    setExtraDiscount('0')
    setCustomerName('')
    setCustomerPhone('')
    setCustomer(null)
    setSplitPayment(false)
    setTenderAmounts({})
    setPaymentDueDate('')
    setApprovalReason('')
    setPricingOpen(false)
    setPriceReason('')
    setOverrides({})
    setCashReceivedInput('')
    setIsDemoTransaction(false)
    resetIdempotencyKey()
    setReceiptTxn(res.data)
    showToast({
      variant: 'success',
      title: `Invoice ${res.data.invoiceNumber} completed`,
      description: `Recorded ${formatINR(res.data.totalAmount, true)} (${res.data.paymentMethod}).`,
    })
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Point of Sale Billing"
        description="Scan Code 128 or EAN barcodes, apply discounts, verify live stock, and generate server-validated invoices."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={toggleScannerSound}
              title={scannerSound ? 'Mute scanner beep' : 'Enable scanner beep'}
            >
              {scannerSound ? (
                <Volume2 className="h-3.5 w-3.5 text-[#059669]" />
              ) : (
                <VolumeX className="h-3.5 w-3.5 text-slate-400" />
              )}
              {scannerSound ? 'Beep On' : 'Muted'}
            </Button>
            <Badge variant="secondary">F2 Scan · F4 Search · F8 Disc · F9 Pay</Badge>
            <Badge variant="outline">Payment Mode Recorded Only</Badge>
          </div>
        }
      />

      <div className="grid gap-6 lg:grid-cols-12">
        {/* Left: Barcode Scanner + Product Catalog */}
        <div className="min-w-0 space-y-4 lg:col-span-7 xl:col-span-8">
          <Card>
            <CardContent className="space-y-3 p-4">
              {/* USB Keyboard-Wedge Barcode Scanner Form */}
              <form onSubmit={handleBarcodeLookup} className="flex flex-col gap-2 sm:flex-row">
                <div className="relative flex-1">
                  <Barcode className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-[#059669]" />
                  <Input
                    ref={barcodeInputRef}
                    value={barcodeInput}
                    onChange={(e) => setBarcodeInput(e.target.value)}
                    placeholder="Scan barcode or SKU (F2) & press Enter..."
                    aria-label="Barcode or SKU lookup"
                    className="pl-9 font-mono text-xs"
                  />
                </div>
                <Button
                  type="submit"
                  variant="secondary"
                  disabled={lookingUpBarcode}
                  className="shrink-0"
                >
                  {lookingUpBarcode ? (
                    <>
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      Looking up...
                    </>
                  ) : (
                    'Add by Barcode'
                  )}
                </Button>
              </form>

              {/* Search, Category & Out-of-Stock Toggle */}
              <div className="grid gap-2 sm:grid-cols-12">
                <div className="relative sm:col-span-5">
                  <Search className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-slate-400" />
                  <Input
                    ref={searchInputRef}
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    placeholder="Search name, SKU, brand (F4)..."
                    aria-label="Search POS products"
                    className="pl-9"
                  />
                </div>
                <div className="sm:col-span-4">
                  <Select value={categoryFilter} onValueChange={setCategoryFilter}>
                    <SelectTrigger aria-label="Filter POS category">
                      <SelectValue placeholder="All Categories" />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="all">All Categories</SelectItem>
                      {categories.map((cat) => (
                        <SelectItem key={cat.id} value={cat.name}>
                          {cat.name}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
                <div className="flex items-center justify-end gap-2 sm:col-span-3">
                  <Switch
                    id="hide-oos"
                    checked={hideOutOfStock}
                    onCheckedChange={setHideOutOfStock}
                  />
                  <Label htmlFor="hide-oos" className="cursor-pointer text-xs text-slate-600">
                    In stock only
                  </Label>
                </div>
              </div>
            </CardContent>
          </Card>

          {/* Product Grid */}
          {filteredProducts.length === 0 ? (
            <Card className="p-6">
              <EmptyState
                icon={ShoppingBag}
                title="No matching catalog items"
                description="Try clearing the search query or unchecking 'In stock only'."
              />
            </Card>
          ) : (
            <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
              {filteredProducts.map((product) => {
                const status = getStockStatus(product)
                const disabled = sellable(product) <= 0
                return (
                  <button
                    key={product.id}
                    type="button"
                    disabled={disabled}
                    onClick={() => addProductToCart(product)}
                    className="group flex flex-col justify-between rounded-lg border border-slate-200 bg-white p-3.5 text-left transition-colors hover:border-[#059669] hover:bg-emerald-50/20 disabled:cursor-not-allowed disabled:opacity-55"
                  >
                    <div className="space-y-1.5">
                      <div className="flex items-start justify-between gap-2">
                        <span className="font-mono text-[11px] text-slate-400">{product.sku}</span>
                        <StockStatusBadge status={status} />
                      </div>
                      <p className="line-clamp-2 text-sm font-semibold text-slate-900 group-hover:text-[#059669]">
                        {product.name}
                      </p>
                      <p className="text-xs text-slate-500">
                        {product.brand} · {product.colour}
                        {settings.isGstRegistered && ` · ${product.taxRate ?? 0}% GST`}
                      </p>
                    </div>

                    <div className="mt-3 flex items-center justify-between border-t border-slate-100 pt-2.5">
                      <span className="tabular-nums text-sm font-bold text-slate-900">
                        {formatINR(product.sellingPrice, true)}
                      </span>
                      <span className="tabular-nums text-[11px] font-medium text-slate-500">
                        {sellable(product) === product.stockQuantity ? `${product.stockQuantity} in stock` : `${sellable(product)} available · ${product.stockQuantity} physical`}
                      </span>
                    </div>
                  </button>
                )
              })}
            </div>
          )}
        </div>

        {/* Right: Active Cart & Checkout Panel */}
        <div className="lg:col-span-5 xl:col-span-4">
          <Card className="sticky top-20">
            <CardHeader className="border-b border-slate-100 pb-3">
              <div className="flex items-center justify-between">
                <CardTitle>
                  Current Bill ({cart.reduce((sum, i) => sum + i.quantity, 0)} items)
                </CardTitle>
                {cart.length > 0 && (
                  <button
                    type="button"
                    onClick={() => setClearCartOpen(true)}
                    className="text-xs font-medium text-red-600 hover:underline"
                  >
                    Clear Cart
                  </button>
                )}
              </div>
            </CardHeader>

            <CardContent className="space-y-4 p-4">
              {checkoutError && (
                <div
                  role="alert"
                  className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs font-medium text-red-700"
                >
                  {checkoutError}
                </div>
              )}

              {cart.length === 0 ? (
                <div className="py-10 text-center text-xs text-slate-500">
                  Scan a barcode (`F2`) or click a product card to start billing.
                </div>
              ) : (
                <div className="max-h-72 space-y-2.5 overflow-y-auto pr-1">
                  {displayedCart.map((item, index) => {
                    const liveProd = products.find((p) => p.id === item.product.id)
                    const maxStock = sellable(liveProd ?? item.product)
                    const { grossLine, itemDiscount } = localTotals.lines[index]
                    return (
                      <div
                        key={item.product.id}
                        className="rounded-md border border-slate-200 bg-slate-50/70 p-2.5 text-xs"
                      >
                        <div className="flex items-start justify-between gap-2">
                          <div className="min-w-0">
                            <p className="break-words font-semibold text-slate-900">
                              {item.product.name}
                            </p>
                            <p className="tabular-nums text-[11px] text-slate-500">
                              Unit {formatINR(item.product.sellingPrice, true)} × {item.quantity} = Line{' '}
                              <strong className="text-slate-800">{formatINR(grossLine - itemDiscount, true)}</strong>
                            </p>
                          </div>
                          <button
                            type="button"
                            aria-label={`Remove ${item.product.name}`}
                            onClick={() => updateCartQuantity(item.product.id, 0)}
                            className="rounded p-1 text-slate-400 hover:bg-red-50 hover:text-red-600"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>

                        <div className="mt-2 flex items-center justify-between gap-2">
                          <div className="inline-flex items-center rounded border border-slate-200 bg-white">
                            <button
                              type="button"
                              aria-label={`Decrease quantity of ${item.product.name}`}
                              onClick={() =>
                                updateCartQuantity(item.product.id, item.quantity - 1)
                              }
                              className="px-2 py-1 text-slate-600 hover:bg-slate-100"
                            >
                              <Minus className="h-3 w-3" />
                            </button>
                            <span className="tabular-nums px-2.5 text-xs font-semibold text-slate-900">
                              {item.quantity}
                            </span>
                            <button
                              type="button"
                              aria-label={`Increase quantity of ${item.product.name}`}
                              onClick={() =>
                                updateCartQuantity(item.product.id, item.quantity + 1)
                              }
                              className="px-2 py-1 text-slate-600 hover:bg-slate-100"
                            >
                              <Plus className="h-3 w-3" />
                            </button>
                          </div>

                          <div className="flex items-center gap-1.5">
                            <Label
                              htmlFor={`disc-${item.product.id}`}
                              className="text-[11px] text-slate-500"
                            >
                              Disc %
                            </Label>
                            <Input
                              id={`disc-${item.product.id}`}
                              type="number"
                              min={0}
                              max={50}
                              value={item.discountPercent}
                              onChange={(e) =>
                                updateItemDiscount(item.product.id, Number(e.target.value))
                              }
                              className="h-7 w-14 px-1.5 text-center text-xs tabular-nums"
                            />
                          </div>
                        </div>

                        {item.quantity > maxStock && (
                          <p className="mt-1.5 text-[11px] font-medium text-red-600">
                            Exceeds live stock ({maxStock} left)
                          </p>
                        )}
                      </div>
                    )
                  })}
                </div>
              )}

              {/* Customer, Discount & Tax Supply Controls */}
              <div className="space-y-3 border-t border-slate-100 pt-3">
                <div className="grid gap-2 sm:grid-cols-2">
                  <div className="space-y-1">
                    <Label htmlFor="pos-customer">Customer Name</Label>
                    <Input
                      id="pos-customer"
                      placeholder="Walk-in Customer"
                      value={customerName}
                      onChange={(e) => setCustomerName(e.target.value)}
                    />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="pos-phone">Customer Phone (Optional)</Label>
                    <Input
                      id="pos-phone"
                      placeholder="10-digit phone"
                      value={customerPhone}
                      onChange={(e) => setCustomerPhone(e.target.value)}
                    />
                  </div>
                </div>

                <div className="space-y-1">
                  <div className="flex items-center justify-between">
                    <Label htmlFor="pos-extra-discount">Bill Discount (F8)</Label>
                    <div className="inline-flex rounded border border-slate-200 bg-slate-50 p-0.5 text-[11px]">
                      <button
                        type="button"
                        onClick={() => {
                          resetIdempotencyKey()
                          setDiscountMode('AMOUNT')
                          setExtraDiscount('0')
                        }}
                        className={`rounded px-2 py-0.5 font-medium ${discountMode === 'AMOUNT' ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-500'}`}
                      >
                        ₹ Fixed
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          resetIdempotencyKey()
                          setDiscountMode('PERCENT')
                          setExtraDiscount('0')
                        }}
                        className={`rounded px-2 py-0.5 font-medium ${discountMode === 'PERCENT' ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-500'}`}
                      >
                        % Pct
                      </button>
                    </div>
                  </div>
                  <Input
                    ref={discountInputRef}
                    id="pos-extra-discount"
                    type="number"
                    min={0}
                    max={totals.maxExtraAllowed}
                    step="0.01"
                    value={extraDiscount}
                    onChange={(e) => {
                      resetIdempotencyKey()
                      setExtraDiscount(e.target.value)
                    }}
                    className="tabular-nums"
                  />
                  {totals.discountError && (
                    <p className="text-xs font-medium text-red-600">{totals.discountError}</p>
                  )}
                </div>

                {settings.isGstRegistered && (
                  <div className="space-y-1">
                    <Label htmlFor="pos-tax-supply">GST Supply Type</Label>
                    <Select
                      value={taxSupplyType}
                      onValueChange={(v) => setTaxSupplyType(v as TaxSupplyType)}
                    >
                      <SelectTrigger id="pos-tax-supply">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value="INTRA_STATE">Intra-State (CGST + SGST)</SelectItem>
                        <SelectItem value="INTER_STATE">Inter-State (IGST)</SelectItem>
                      </SelectContent>
                    </Select>
                  </div>
                )}

                <div className="flex flex-wrap items-center gap-2">
                  <Button type="button" size="sm" variant="outline" onClick={() => setCustomerPicker(true)}>
                    {customer ? 'Change customer' : 'Select customer'}
                  </Button>
                  {customer && <span className="text-xs font-medium">{customer.name} · {customer.reference}</span>}
                  {customer && <Button size="sm" variant="ghost" onClick={() => {
                    resetIdempotencyKey()
                    setCustomer(null)
                    setCustomerName('')
                    setCustomerPhone('')
                  }}>Clear customer</Button>}
                </div>

                {isAdmin && <Button type="button" size="sm" variant="outline" onClick={() => {
                  resetIdempotencyKey()
                  setPricingOpen((value) => !value)
                }}>{pricingOpen ? 'Use catalogue pricing' : 'Price overrides and approvals'}</Button>}
                {pricingOpen && isAdmin && <div className="grid gap-2 rounded border p-3 sm:grid-cols-2">
                  {cart.map((item) => {
                    const catalogItem = products.find((candidate) => candidate.id === item.product.id) ?? item.product
                    const rawOverride = overrides[item.product.id] ?? ''
                    const parsedOverride = rawOverride.trim() ? Number(rawOverride) : null
                    const effectiveUnit = parsedOverride !== null && Number.isFinite(parsedOverride) && parsedOverride > 0
                      ? parsedOverride
                      : catalogItem.sellingPrice
                    const highOverride =
                      parsedOverride !== null &&
                      Number.isFinite(parsedOverride) &&
                      parsedOverride > catalogItem.sellingPrice * 2
                    return (
                      <div key={item.product.id} className="space-y-1">
                        <Label className="block">
                          {item.product.name} per-unit price (₹)
                          <Input type="number" min="0.01" step="0.01" value={rawOverride} onChange={(event) => {
                            resetIdempotencyKey()
                            setOverrides({ ...overrides, [item.product.id]: event.target.value })
                          }} />
                        </Label>
                        <p className="tabular-nums text-[11px] text-slate-600">
                          Catalog unit {formatINR(catalogItem.sellingPrice, true)} · Line ({item.quantity} × {formatINR(effectiveUnit, true)}) ={' '}
                          <strong>{formatINR(effectiveUnit * item.quantity, true)}</strong>
                        </p>
                        {highOverride && (
                          <p role="status" className="text-[11px] font-medium text-amber-800">
                            Entered per-unit price is over 2× catalog price; verify you did not enter a multi-unit line total.
                          </p>
                        )}
                      </div>
                    )
                  })}
                  <Label className="block sm:col-span-2">Price approval reason<Input maxLength={500} value={priceReason} onChange={(event) => { resetIdempotencyKey(); setPriceReason(event.target.value) }} /></Label>
                </div>}
                {serverPrice && <p className="text-xs text-slate-600">{serverPrice.lines.filter((line) => line.source !== 'RETAIL').length} lines with special pricing</p>}
                {(priceError || missingCostApproval) && <p role="status" className="text-sm text-amber-900">{priceError || missingCostApproval}</p>}
                <div className="space-y-1.5">
                  <Label>Recorded Payment Mode</Label>
                  <div className="grid grid-cols-2 gap-2 xl:grid-cols-4">
                    {PAYMENT_OPTIONS.map((opt) => {
                      const Icon = opt.icon
                      const active = !splitPayment && paymentMethod === opt.method
                      return (
                        <button
                          key={opt.method}
                          type="button"
                          onClick={() => {
                            resetIdempotencyKey()
                            setSplitPayment(false)
                            setPaymentMethod(opt.method)
                          }}
                          className={`flex flex-col items-center justify-center gap-1 rounded-md border px-2 py-2 text-xs font-medium transition-colors ${
                            active
                              ? 'border-[#059669] bg-emerald-50 text-[#059669]'
                              : 'border-slate-200 bg-white text-slate-600 hover:bg-slate-50'
                          }`}
                        >
                          <Icon className="h-4 w-4" />
                          <span>{opt.method === 'BankTransfer' ? 'Bank' : opt.method}</span>
                        </button>
                      )
                    })}
                  </div>
                </div>

                <Button type="button" size="sm" variant={splitPayment ? 'default' : 'outline'} onClick={() => {
                  resetIdempotencyKey()
                  setSplitPayment((value) => !value)
                }}>Split payment / Udhaar</Button>
                {splitPayment && (
                  <div className="grid gap-2 rounded-md border p-3 sm:grid-cols-2">
                    {PAYMENT_OPTIONS.map(({ method }) => (
                      <Label key={method} className="block">
                        {method === 'BankTransfer' ? 'Bank transfer' : method} amount (₹)
                        <Input type="number" min="0" step="0.01" value={tenderAmounts[method] ?? ''} onChange={(event) => {
                          resetIdempotencyKey()
                          setTenderAmounts({ ...tenderAmounts, [method]: event.target.value })
                        }} />
                      </Label>
                    ))}
                    {splitOutstanding > 0 && <Label className="block">Due date<Input type="date" min={businessToday()} value={paymentDueDate} onChange={(event) => { resetIdempotencyKey(); setPaymentDueDate(event.target.value) }} /></Label>}
                    {isAdmin && splitOutstanding > 0 && <Label className="block">Credit approval reason<Input maxLength={500} value={approvalReason} onChange={(event) => { resetIdempotencyKey(); setApprovalReason(event.target.value) }} /></Label>}
                    <p className="text-sm font-semibold">Udhaar {formatINR(Math.max(0, splitOutstanding) / 100, true)}</p>
                    {splitError && <p role="alert" className="text-sm text-red-700">{splitError}</p>}
                  </div>
                )}

                {!splitPayment && paymentMethod === 'Cash' && (
                  <div className="grid gap-2 rounded-md border border-slate-200 bg-slate-50 p-2.5 sm:grid-cols-2">
                    <div className="space-y-1">
                      <Label htmlFor="pos-cash-received">Cash Received (₹)</Label>
                      <Input
                        id="pos-cash-received"
                        type="number"
                        step="0.01"
                        placeholder={String(totals.grandTotal)}
                        value={cashReceivedInput}
                        onChange={(e) => setCashReceivedInput(e.target.value)}
                        className="tabular-nums bg-white"
                      />
                    </div>
                    <div className="flex flex-col justify-end text-right">
                      <span className="text-[11px] text-slate-500">Change to Return</span>
                      <span
                        className={`tabular-nums text-sm font-bold ${cashShortfall ? 'text-red-600' : 'text-[#059669]'}`}
                      >
                        {cashShortfall ? 'Insufficient Cash' : formatINR(changeDue, true)}
                      </span>
                    </div>
                  </div>
                )}
              </div>

              {/* Admin Verification / Test Transaction Toggle */}
              {isAdmin && (
                <div className="flex items-center justify-between rounded-md border border-amber-200 bg-amber-50/70 px-3 py-2 text-xs">
                  <Label htmlFor="pos-test-demo-bill" className="cursor-pointer font-medium text-amber-900">
                    Mark as verification / test bill (excl. from business reporting)
                  </Label>
                  <Switch
                    id="pos-test-demo-bill"
                    checked={isDemoTransaction}
                    onCheckedChange={setIsDemoTransaction}
                  />
                </div>
              )}

              {/* Totals Summary */}
              <div className="space-y-1.5 rounded-md border border-slate-200 bg-slate-50 p-3 text-xs">
                <div className="flex justify-between text-slate-600">
                  <span>Subtotal</span>
                  <span className="tabular-nums">{formatINR(totals.subtotal, true)}</span>
                </div>
                <div className="flex justify-between text-emerald-700">
                  <span>Discounts</span>
                  <span className="tabular-nums">-{formatINR(totals.discountTotal, true)}</span>
                </div>
                {settings.isGstRegistered ? (
                  <>
                    <div className="flex justify-between text-slate-600">
                      <span>Taxable Revenue</span>
                      <span className="tabular-nums">{formatINR(totals.taxableAmount, true)}</span>
                    </div>
                    {taxSupplyType === 'INTER_STATE' ? (
                      <div className="flex justify-between text-slate-600">
                        <span>IGST</span>
                        <span className="tabular-nums">{formatINR(totals.igstAmount, true)}</span>
                      </div>
                    ) : (
                      <div className="flex justify-between text-slate-600">
                        <span>CGST + SGST</span>
                        <span className="tabular-nums">
                          {formatINR(totals.cgstAmount, true)} + {formatINR(totals.sgstAmount, true)}
                        </span>
                      </div>
                    )}
                  </>
                ) : (
                  <div className="flex justify-between text-slate-500">
                    <span>Tax (Store GST Unregistered)</span>
                    <span className="tabular-nums">{formatINR(0, true)}</span>
                  </div>
                )}
                <div className="flex justify-between border-t border-slate-200 pt-2 text-sm font-bold text-slate-900">
                  <span>Grand Total</span>
                  <span className="tabular-nums">{formatINR(totals.grandTotal, true)}</span>
                </div>
              </div>

              <Button
                type="button"
                className="w-full"
                size="lg"
                disabled={
                  cart.length === 0 ||
                  hasStockConflict ||
                  Boolean(totals.discountError) ||
                  cashShortfall ||
                  Boolean(splitError || priceError || missingCostApproval) ||
                  isCheckingOut
                }
                onClick={() => setCheckoutConfirmOpen(true)}
              >
                {isCheckingOut ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Processing Checkout...
                  </>
                ) : (
                  `Complete Checkout (F9) · ${formatINR(totals.grandTotal, true)}`
                )}
              </Button>
            </CardContent>
          </Card>
        </div>
      </div>

      <ConfirmDialog
        open={clearCartOpen}
        onOpenChange={setClearCartOpen}
        title="Clear Current Cart?"
        description="Remove all scanned items and reset bill discounts from the active POS bill?"
        confirmLabel="Clear Cart"
        onConfirm={() => {
          setCart([])
          setExtraDiscount('0')
          setCashReceivedInput('')
          setTenderAmounts({})
          setPricingOpen(false)
          setPriceReason('')
          setOverrides({})
          resetIdempotencyKey()
          setClearCartOpen(false)
        }}
      />

      <ConfirmDialog
        open={checkoutConfirmOpen}
        onOpenChange={setCheckoutConfirmOpen}
        title="Confirm & Record Checkout?"
        description={`Confirm ${settings.isGstRegistered ? 'Tax Invoice' : 'Ordinary Retail Bill'} for ${formatINR(totals.grandTotal, true)}?`}
        confirmLabel={`Confirm ${formatINR(totals.grandTotal, true)}`}
        variant="default"
        onConfirm={() => void executeCheckout()}
      />

      {customerPicker && <CustomerPicker isAdmin={isAdmin} allowCreate onClose={() => setCustomerPicker(false)} onSelect={(selected) => {
        resetIdempotencyKey()
        setCustomer(selected)
        setCustomerName(selected.name)
        setCustomerPhone(selected.phone)
        setCustomerPicker(false)
      }} />}
      <InvoicePrintModal
        open={Boolean(receiptTxn)}
        onOpenChange={(open) => {
          if (!open) setReceiptTxn(null)
        }}
        transaction={receiptTxn}
        settings={settings}
      />
    </div>
  )
}

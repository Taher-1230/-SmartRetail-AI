import { useMemo, useRef, useState } from 'react'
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
} from 'lucide-react'
import { PrintableReceiptModal } from '@/components/pos/PrintableReceiptModal'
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
import { useApp } from '@/hooks/useApp'
import { useToast } from '@/hooks/useToast'
import { ApiClientError } from '@/services/apiClient'
import { productService } from '@/services/productService'
import type { CartItem, PaymentMethod, Product, Transaction } from '@/types'
import { getStockStatus } from '@/utils/calculations'
import { formatINR } from '@/utils/formatters'

const PAYMENT_OPTIONS: Array<{
  method: PaymentMethod
  label: string
  icon: typeof Banknote
}> = [
  { method: 'UPI', label: 'UPI (Recorded)', icon: Smartphone },
  { method: 'Card', label: 'Card (Recorded)', icon: CreditCard },
  { method: 'Cash', label: 'Cash (Recorded)', icon: Banknote },
]

function createIdempotencyKey(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return `pos-${crypto.randomUUID()}`
  }
  return `pos-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`
}

export function PointOfSalePage() {
  const { categories, products, settings, completeCheckout } = useApp()
  const { showToast } = useToast()

  const [barcodeInput, setBarcodeInput] = useState('')
  const [lookingUpBarcode, setLookingUpBarcode] = useState(false)
  const [searchQuery, setSearchQuery] = useState('')
  const [categoryFilter, setCategoryFilter] = useState<string>('all')
  const [cart, setCart] = useState<CartItem[]>([])
  const [extraDiscount, setExtraDiscount] = useState('0')
  const [customerName, setCustomerName] = useState('')
  const [paymentMethod, setPaymentMethod] = useState<PaymentMethod>('UPI')
  const [checkoutError, setCheckoutError] = useState('')
  const [isCheckingOut, setIsCheckingOut] = useState(false)
  const [receiptTxn, setReceiptTxn] = useState<Transaction | null>(null)
  const idempotencyKeyRef = useRef<string>(createIdempotencyKey())

  const resetIdempotencyKey = () => {
    idempotencyKeyRef.current = createIdempotencyKey()
  }

  const filteredProducts = useMemo(() => {
    const q = searchQuery.trim().toLowerCase()
    return products.filter((p) => {
      const matchesCategory = categoryFilter === 'all' || p.category === categoryFilter
      const matchesSearch =
        !q ||
        p.name.toLowerCase().includes(q) ||
        p.sku.toLowerCase().includes(q) ||
        p.barcode.toLowerCase().includes(q) ||
        p.brand.toLowerCase().includes(q)
      return matchesCategory && matchesSearch
    })
  }, [products, searchQuery, categoryFilter])

  const addProductToCart = (product: Product) => {
    setCheckoutError('')
    if (product.stockQuantity <= 0) {
      showToast({
        variant: 'error',
        title: 'Out of stock',
        description: `${product.name} has 0 units available.`,
      })
      return
    }

    resetIdempotencyKey()
    setCart((prev) => {
      const existing = prev.find((item) => item.product.id === product.id)
      if (existing) {
        if (existing.quantity + 1 > product.stockQuantity) {
          showToast({
            variant: 'error',
            title: 'Stock limit reached',
            description: `Only ${product.stockQuantity} units of ${product.name} are available.`,
          })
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
  }

  const handleBarcodeLookup = async (e: React.FormEvent) => {
    e.preventDefault()
    const trimmed = barcodeInput.trim()
    if (!trimmed || lookingUpBarcode) return

    setLookingUpBarcode(true)
    try {
      const found = await productService.getByBarcode(trimmed)
      addProductToCart(found)
      setBarcodeInput('')
    } catch (err) {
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
    }
  }

  const updateCartQuantity = (productId: string, nextQty: number) => {
    setCheckoutError('')
    resetIdempotencyKey()
    if (nextQty <= 0) {
      setCart((prev) => prev.filter((item) => item.product.id !== productId))
      return
    }
    const liveProduct = products.find((p) => p.id === productId)
    const maxAllowed = liveProduct?.stockQuantity ?? 0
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

  const totals = useMemo(() => {
    const subtotal = cart.reduce(
      (sum, item) => sum + item.product.sellingPrice * item.quantity,
      0,
    )
    const itemDiscountSum = cart.reduce((sum, item) => {
      const gross = item.product.sellingPrice * item.quantity
      return sum + Math.round((gross * item.discountPercent) / 100)
    }, 0)
    const maxExtraDiscount = Math.max(0, subtotal - itemDiscountSum)
    const trimmedExtra = extraDiscount.trim()
    const parsedExtra = trimmedExtra === '' ? 0 : Number(trimmedExtra)
    let discountError = ''
    if (!Number.isFinite(parsedExtra) || parsedExtra < 0) {
      discountError = 'Bill discount cannot be negative.'
    } else if (parsedExtra > maxExtraDiscount) {
      discountError = `Bill discount cannot exceed ${formatINR(maxExtraDiscount)}.`
    }
    const safeExtra =
      discountError === '' ? Math.round(parsedExtra) : Math.max(0, Math.min(0, maxExtraDiscount))
    const discountTotal = itemDiscountSum + safeExtra
    const netBeforeTax = Math.max(0, subtotal - discountTotal)
    const taxAmount = Math.round((netBeforeTax * settings.gstRatePercent) / 100)
    const grandTotal = netBeforeTax + taxAmount
    return {
      subtotal,
      discountTotal,
      taxAmount,
      grandTotal,
      safeExtra,
      maxExtraDiscount,
      discountError,
    }
  }, [cart, extraDiscount, settings.gstRatePercent])

  const hasStockConflict = cart.some((item) => {
    const live = products.find((p) => p.id === item.product.id)
    return !live || item.quantity > live.stockQuantity
  })

  const handleCheckout = async () => {
    if (isCheckingOut) return
    if (totals.discountError) {
      setCheckoutError(totals.discountError)
      return
    }
    setCheckoutError('')
    setIsCheckingOut(true)
    const res = await completeCheckout({
      cart,
      extraDiscountAmount: totals.safeExtra,
      paymentMethod,
      customerName: customerName.trim() || 'Walk-in Customer',
      idempotencyKey: idempotencyKeyRef.current,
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
    resetIdempotencyKey()
    setReceiptTxn(res.data)
    showToast({
      variant: 'success',
      title: `Invoice ${res.data.invoiceNumber} completed`,
      description: `Recorded ${formatINR(res.data.totalAmount)} (${paymentMethod}).`,
    })
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Point of Sale Billing"
        description="Scan barcodes, apply discounts, verify live stock, and create server-validated GST invoices."
        actions={
          <Badge variant="secondary">Payment Mode Recorded Only · No Gateway</Badge>
        }
      />

      <div className="grid gap-6 lg:grid-cols-12">
        {/* Left: Barcode Lookup + Product Catalog */}
        <div className="min-w-0 space-y-4 lg:col-span-7 xl:col-span-8">
          <Card>
            <CardContent className="space-y-3 p-4">
              {/* Barcode Scanner Form */}
              <form onSubmit={handleBarcodeLookup} className="flex flex-col gap-2 sm:flex-row">
                <div className="relative flex-1">
                  <Barcode className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-[#059669]" />
                  <Input
                    value={barcodeInput}
                    onChange={(e) => setBarcodeInput(e.target.value)}
                    placeholder="Scan barcode or SKU (e.g., 8901425001012 / SR-TB-001) & press Enter"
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

              {/* Search & Category Filters */}
              <div className="grid gap-2 sm:grid-cols-12">
                <div className="relative sm:col-span-7">
                  <Search className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-slate-400" />
                  <Input
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    placeholder="Search catalog by name or brand..."
                    aria-label="Search POS products"
                    className="pl-9"
                  />
                </div>
                <div className="sm:col-span-5">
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
              </div>
            </CardContent>
          </Card>

          {/* Product Grid */}
          {filteredProducts.length === 0 ? (
            <EmptyState
              icon={ShoppingBag}
              title="No products match your search"
              description="Try a different keyword or switch back to All Categories."
              action={
                <Button
                  variant="outline"
                  onClick={() => {
                    setSearchQuery('')
                    setCategoryFilter('all')
                  }}
                >
                  Reset Catalog Filter
                </Button>
              }
            />
          ) : (
            <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
              {filteredProducts.map((product) => {
                const status = getStockStatus(product)
                const outOfStock = product.stockQuantity <= 0
                const inCartQty =
                  cart.find((item) => item.product.id === product.id)?.quantity ?? 0

                return (
                  <button
                    key={product.id}
                    type="button"
                    disabled={outOfStock}
                    onClick={() => addProductToCart(product)}
                    className="flex flex-col justify-between rounded-lg border border-slate-200 bg-white p-4 text-left shadow-2xs transition-colors hover:border-[#059669] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-600 disabled:cursor-not-allowed disabled:bg-slate-50 disabled:opacity-60"
                  >
                    <div>
                      <div className="flex items-start justify-between gap-2">
                        <span className="font-mono text-[11px] text-slate-400">
                          {product.sku}
                        </span>
                        <StockStatusBadge status={status} />
                      </div>
                      <p className="mt-2 line-clamp-2 text-sm font-semibold text-slate-900">
                        {product.name}
                      </p>
                      <p className="mt-0.5 text-xs text-slate-500">
                        {product.brand} · {product.colour} · {product.size}
                      </p>
                    </div>

                    <div className="mt-3 flex items-center justify-between border-t border-slate-100 pt-2.5">
                      <span className="tabular-nums text-sm font-bold text-slate-900">
                        {formatINR(product.sellingPrice)}
                      </span>
                      <span className="tabular-nums text-xs text-slate-500">
                        {outOfStock
                          ? 'Unavailable'
                          : inCartQty > 0
                            ? `${inCartQty} in cart · ${product.stockQuantity} left`
                            : `${product.stockQuantity} in stock`}
                      </span>
                    </div>
                  </button>
                )
              })}
            </div>
          )}
        </div>

        {/* Right: Shopping Cart & Checkout */}
        <div className="min-w-0 lg:col-span-5 xl:col-span-4">
          <Card className="lg:sticky lg:top-20">
            <CardHeader className="flex flex-row items-center justify-between border-b border-slate-100 pb-3">
              <CardTitle className="tabular-nums flex items-center gap-2">
                <ShoppingBag className="h-4 w-4 text-[#059669]" />
                Current Bill ({cart.reduce((s, c) => s + c.quantity, 0)} items)
              </CardTitle>
              {cart.length > 0 && (
                <button
                  type="button"
                  onClick={() => {
                    setCart([])
                    setCheckoutError('')
                    resetIdempotencyKey()
                  }}
                  className="text-xs font-medium text-red-600 hover:underline"
                >
                  Clear Cart
                </button>
              )}
            </CardHeader>

            <CardContent className="space-y-4 pt-4">
              <div className="space-y-1.5">
                <Label htmlFor="pos-customer">Customer Name (Optional)</Label>
                <Input
                  id="pos-customer"
                  value={customerName}
                  onChange={(e) => setCustomerName(e.target.value)}
                  placeholder="Walk-in Customer"
                />
              </div>

              {cart.length === 0 ? (
                <div className="rounded-md border border-dashed border-slate-200 bg-slate-50/60 px-4 py-8 text-center text-xs text-slate-500">
                  Scan a barcode or select an in-stock product to start building the invoice.
                </div>
              ) : (
                <div className="max-h-72 space-y-2.5 overflow-y-auto pr-1">
                  {cart.map((item) => {
                    const liveStock =
                      products.find((p) => p.id === item.product.id)?.stockQuantity ?? 0
                    const lineGross = item.product.sellingPrice * item.quantity
                    const lineDiscount = Math.round((lineGross * item.discountPercent) / 100)
                    const lineNet = lineGross - lineDiscount

                    return (
                      <div
                        key={item.product.id}
                        className="rounded-md border border-slate-200 bg-slate-50/60 p-3"
                      >
                        <div className="flex items-start justify-between gap-2">
                          <div className="min-w-0">
                            <p className="truncate text-xs font-semibold text-slate-900">
                              {item.product.name}
                            </p>
                            <p className="tabular-nums text-[11px] text-slate-500">
                              {formatINR(item.product.sellingPrice)} each · Stock: {liveStock}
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

                        <div className="mt-2.5 flex items-center justify-between gap-2">
                          <div className="inline-flex items-center rounded-md border border-slate-200 bg-white">
                            <button
                              type="button"
                              aria-label="Decrease quantity"
                              onClick={() =>
                                updateCartQuantity(item.product.id, item.quantity - 1)
                              }
                              className="px-2 py-1 text-slate-600 hover:bg-slate-100"
                            >
                              <Minus className="h-3 w-3" />
                            </button>
                            <span className="tabular-nums min-w-7 text-center text-xs font-semibold text-slate-900">
                              {item.quantity}
                            </span>
                            <button
                              type="button"
                              aria-label="Increase quantity"
                              onClick={() =>
                                updateCartQuantity(item.product.id, item.quantity + 1)
                              }
                              className="px-2 py-1 text-slate-600 hover:bg-slate-100"
                            >
                              <Plus className="h-3 w-3" />
                            </button>
                          </div>

                          <div className="flex items-center gap-1.5">
                            <label
                              htmlFor={`disc-${item.product.id}`}
                              className="text-[11px] text-slate-500"
                            >
                              Disc %
                            </label>
                            <input
                              id={`disc-${item.product.id}`}
                              type="number"
                              min={0}
                              max={50}
                              value={item.discountPercent}
                              onChange={(e) =>
                                updateItemDiscount(
                                  item.product.id,
                                  Number.parseInt(e.target.value, 10),
                                )
                              }
                              className="tabular-nums h-7 w-14 rounded border border-slate-200 bg-white px-1.5 text-right text-xs"
                            />
                          </div>

                          <span className="tabular-nums text-xs font-bold text-slate-900">
                            {formatINR(lineNet)}
                          </span>
                        </div>
                      </div>
                    )
                  })}
                </div>
              )}

              {/* Extra Discount */}
              <div className="space-y-1 border-t border-slate-100 pt-3">
                <div className="flex items-center justify-between gap-3">
                  <Label htmlFor="pos-extra-discount">Bill Discount (₹)</Label>
                  <Input
                    id="pos-extra-discount"
                    type="number"
                    min={0}
                    max={totals.maxExtraDiscount}
                    value={extraDiscount}
                    onChange={(e) => {
                      setExtraDiscount(e.target.value)
                      setCheckoutError('')
                      resetIdempotencyKey()
                    }}
                    className="tabular-nums h-8 w-28 text-right"
                  />
                </div>
                {totals.discountError && (
                  <p role="alert" className="text-right text-[11px] font-medium text-red-600">
                    {totals.discountError}
                  </p>
                )}
              </div>

              {/* Payment Method */}
              <div className="space-y-1.5">
                <Label>Recorded Payment Method</Label>
                <div className="grid grid-cols-3 gap-2">
                  {PAYMENT_OPTIONS.map(({ method, label, icon: Icon }) => (
                    <button
                      key={method}
                      type="button"
                      onClick={() => setPaymentMethod(method)}
                      className={
                        paymentMethod === method
                          ? 'flex flex-col items-center gap-1 rounded-md border border-[#059669] bg-emerald-50 p-2.5 text-xs font-semibold text-[#059669]'
                          : 'flex flex-col items-center gap-1 rounded-md border border-slate-200 bg-white p-2.5 text-xs font-medium text-slate-600 hover:bg-slate-50'
                      }
                    >
                      <Icon className="h-4 w-4" />
                      <span>{method}</span>
                      <span className="sr-only">{label}</span>
                    </button>
                  ))}
                </div>
              </div>

              {/* Totals Summary */}
              <div className="tabular-nums space-y-1.5 rounded-md border border-slate-200 bg-slate-50 p-3 text-xs">
                <div className="flex justify-between text-slate-600">
                  <span>Estimated Subtotal</span>
                  <span>{formatINR(totals.subtotal)}</span>
                </div>
                <div className="flex justify-between text-emerald-700">
                  <span>Estimated Discount</span>
                  <span>-{formatINR(totals.discountTotal)}</span>
                </div>
                <div className="flex justify-between text-slate-600">
                  <span>Estimated GST ({settings.gstRatePercent}%)</span>
                  <span>{formatINR(totals.taxAmount)}</span>
                </div>
                <div className="flex justify-between border-t border-slate-200 pt-2 text-base font-bold text-slate-900">
                  <span>Estimated Total</span>
                  <span>{formatINR(totals.grandTotal)}</span>
                </div>
              </div>

              {hasStockConflict && (
                <p
                  role="alert"
                  className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs font-medium text-red-700"
                >
                  One or more cart items exceed currently available stock. Adjust quantities to proceed.
                </p>
              )}

              {checkoutError && (
                <p
                  role="alert"
                  className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs font-medium text-red-700"
                >
                  {checkoutError}
                </p>
              )}

              <Button
                type="button"
                className="tabular-nums w-full"
                size="lg"
                disabled={
                  isCheckingOut ||
                  cart.length === 0 ||
                  hasStockConflict ||
                  Boolean(totals.discountError)
                }
                onClick={() => void handleCheckout()}
              >
                {isCheckingOut ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Recording Sale...
                  </>
                ) : (
                  `Complete Checkout (${formatINR(totals.grandTotal)})`
                )}
              </Button>
            </CardContent>
          </Card>
        </div>
      </div>

      <PrintableReceiptModal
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

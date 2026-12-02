import type {
  CartItem,
  PaymentMethod,
  Product,
  Transaction,
  TransactionItem,
} from '@/types'
import { generateInvoiceNumber } from '@/utils/calculations'

export interface CheckoutInput {
  cart: CartItem[]
  extraDiscountAmount: number
  gstRatePercent: number
  paymentMethod: PaymentMethod
  customerName: string
  customerPhone?: string
  cashierName: string
}

export interface CheckoutResult {
  transaction?: Transaction
  updatedProducts: Product[]
  error?: string
}

function createUniqueInvoiceNumber(existing: Transaction[], date: Date): string {
  const existingSet = new Set(existing.map((t) => t.invoiceNumber))
  let counter = existing.length
  let candidate = generateInvoiceNumber(counter, date)
  while (existingSet.has(candidate)) {
    counter += 1
    candidate = generateInvoiceNumber(counter, date)
  }
  return candidate
}

/**
 * POS billing & transaction service.
 * Day 2 FastAPI targets:
 * - GET /api/v1/transactions
 * - POST /api/v1/transactions/checkout
 */
export const transactionService = {
  processCheckout(
    products: Product[],
    existingTransactions: Transaction[],
    input: CheckoutInput,
  ): CheckoutResult {
    if (input.cart.length === 0) {
      return { updatedProducts: products, error: 'Cart is empty. Add products before checkout.' }
    }

    if (!Number.isFinite(input.extraDiscountAmount) || input.extraDiscountAmount < 0) {
      return {
        updatedProducts: products,
        error: 'Bill discount cannot be negative.',
      }
    }

    const productMap = new Map(products.map((p) => [p.id, p]))

    // Validate stock availability, quantities, and per-item discounts
    for (const cartItem of input.cart) {
      const liveProduct = productMap.get(cartItem.product.id)
      if (!liveProduct) {
        return {
          updatedProducts: products,
          error: `"${cartItem.product.name}" is no longer in the catalog.`,
        }
      }
      if (!Number.isInteger(cartItem.quantity) || cartItem.quantity <= 0) {
        return {
          updatedProducts: products,
          error: `Quantity for "${liveProduct.name}" must be a positive whole number.`,
        }
      }
      if (
        !Number.isFinite(cartItem.discountPercent) ||
        cartItem.discountPercent < 0 ||
        cartItem.discountPercent > 50
      ) {
        return {
          updatedProducts: products,
          error: `Item discount for "${liveProduct.name}" must be between 0% and 50%.`,
        }
      }
      if (cartItem.quantity > liveProduct.stockQuantity) {
        return {
          updatedProducts: products,
          error: `Insufficient stock for "${liveProduct.name}". Requested ${cartItem.quantity}, available ${liveProduct.stockQuantity}.`,
        }
      }
    }

    const now = new Date()
    const items: TransactionItem[] = input.cart.map((cartItem) => {
      const live = productMap.get(cartItem.product.id)!
      const grossLine = live.sellingPrice * cartItem.quantity
      const itemDiscount = Math.round((grossLine * cartItem.discountPercent) / 100)
      return {
        productId: live.id,
        productName: live.name,
        sku: live.sku,
        category: live.category,
        quantity: cartItem.quantity,
        unitPrice: live.sellingPrice,
        unitCost: live.purchasePrice,
        discountAmount: itemDiscount,
        lineTotal: grossLine - itemDiscount,
      }
    })

    const subtotal = items.reduce((sum, item) => sum + item.unitPrice * item.quantity, 0)
    const itemDiscountSum = items.reduce((sum, item) => sum + item.discountAmount, 0)
    const maxExtraDiscount = Math.max(0, subtotal - itemDiscountSum)

    if (input.extraDiscountAmount > maxExtraDiscount) {
      return {
        updatedProducts: products,
        error: `Bill discount (${input.extraDiscountAmount}) exceeds remaining payable subtotal (${maxExtraDiscount}).`,
      }
    }

    const discountTotal = itemDiscountSum + input.extraDiscountAmount
    const netBeforeTax = Math.max(0, subtotal - discountTotal)
    const taxAmount = Math.round((netBeforeTax * input.gstRatePercent) / 100)
    const totalAmount = netBeforeTax + taxAmount
    const totalCost = items.reduce((sum, item) => sum + item.unitCost * item.quantity, 0)
    const grossProfit = netBeforeTax - totalCost

    const transaction: Transaction = {
      id: `txn-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
      invoiceNumber: createUniqueInvoiceNumber(existingTransactions, now),
      createdAt: now.toISOString(),
      customerName: input.customerName.trim() || 'Walk-in Customer',
      customerPhone: input.customerPhone?.trim() || undefined,
      paymentMethod: input.paymentMethod,
      items,
      subtotal,
      discountTotal,
      taxAmount,
      totalAmount,
      grossProfit,
      cashierName: input.cashierName,
    }

    const qtyById = new Map(input.cart.map((c) => [c.product.id, c.quantity]))
    const updatedProducts = products.map((product) => {
      const deducted = qtyById.get(product.id)
      if (!deducted) return product
      return {
        ...product,
        stockQuantity: Math.max(0, product.stockQuantity - deducted),
        updatedAt: now.toISOString(),
      }
    })

    return { transaction, updatedProducts }
  },
}

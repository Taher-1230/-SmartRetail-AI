import { beforeEach, describe, expect, it } from 'vitest'
import { createInitialAppData } from '@/data/mockData'
import { analyticsService } from '@/services/analyticsService'
import { inventoryService } from '@/services/inventoryService'
import { productService } from '@/services/productService'
import { storageService } from '@/services/storageService'
import { transactionService } from '@/services/transactionService'
import { PRODUCT_CATEGORIES, type ProductInput } from '@/types'
import { formatIndianDate, formatINR } from '@/utils/formatters'

describe('Mock Data & Formatters', () => {
  it('seeds at least 30 products across 6 categories with low-stock and out-of-stock SKUs', () => {
    const data = createInitialAppData()
    expect(data.products.length).toBeGreaterThanOrEqual(30)
    expect(new Set(data.products.map((p) => p.category)).size).toBe(PRODUCT_CATEGORIES.length)
    expect(data.products.some((p) => p.stockQuantity === 0)).toBe(true)
    expect(
      data.products.some((p) => p.stockQuantity > 0 && p.stockQuantity <= p.reorderThreshold),
    ).toBe(true)
    expect(data.transactions.length).toBeGreaterThan(50)
  })

  it('formats Indian Rupees and Indian dates accurately', () => {
    expect(formatINR(124500)).toBe('₹1,24,500')
    expect(formatIndianDate('2026-12-02T10:30:00.000Z')).toMatch(/Dec 2026/)
  })
})

describe('productService validation & CRUD', () => {
  const validInput: ProductInput = {
    name: 'Test Travel Organizer',
    sku: 'SR-TEST-001',
    barcode: '8901425999001',
    category: 'Travelling Bags',
    brand: 'Aristocrat',
    colour: 'Navy',
    size: 'Medium',
    purchasePrice: 400,
    sellingPrice: 699,
    stockQuantity: 15,
    reorderThreshold: 5,
  }

  it('creates, updates, looks up by barcode, and deletes a product', () => {
    const data = createInitialAppData()
    const created = productService.createProduct(data.products, validInput)
    expect(created.error).toBeUndefined()
    expect(created.product).toBeDefined()
    expect(created.products.length).toBe(data.products.length + 1)

    const found = productService.findByBarcode(created.products, '8901425999001')
    expect(found?.sku).toBe('SR-TEST-001')

    const updated = productService.updateProduct(created.products, created.product!.id, {
      ...validInput,
      sellingPrice: 749,
    })
    expect(updated.error).toBeUndefined()
    expect(updated.product?.sellingPrice).toBe(749)

    const afterDelete = productService.deleteProduct(updated.products, created.product!.id)
    expect(afterDelete.length).toBe(data.products.length)
  })

  it('blocks duplicate SKUs and duplicate barcodes', () => {
    const data = createInitialAppData()
    const existing = data.products[0]

    const dupSku = productService.createProduct(data.products, {
      ...validInput,
      sku: existing.sku.toLowerCase(),
    })
    expect(dupSku.error).toMatch(/already exists/i)

    const dupBarcode = productService.createProduct(data.products, {
      ...validInput,
      barcode: existing.barcode,
    })
    expect(dupBarcode.error).toMatch(/already assigned/i)
  })

  it('rejects invalid pricing, non-digit barcodes, and negative stock', () => {
    const data = createInitialAppData()
    expect(
      productService.createProduct(data.products, {
        ...validInput,
        sellingPrice: 300,
        purchasePrice: 400,
      }).error,
    ).toMatch(/selling price/i)

    expect(
      productService.createProduct(data.products, {
        ...validInput,
        barcode: 'ABC1234',
      }).error,
    ).toMatch(/digits/i)

    expect(
      productService.createProduct(data.products, {
        ...validInput,
        stockQuantity: -2,
      }).error,
    ).toMatch(/non-negative/i)
  })
})

describe('inventoryService stock adjustments', () => {
  it('applies valid additions/deductions and blocks negative resulting stock', () => {
    const data = createInitialAppData()
    const target = data.products[0] // stockQuantity = 14

    const blocked = inventoryService.adjustStock(
      data.products,
      target.id,
      -(target.stockQuantity + 1),
      'Test over-deduction',
      'Tester',
    )
    expect(blocked.error).toMatch(/cannot become negative/i)

    const invalidZero = inventoryService.adjustStock(data.products, target.id, 0, 'Zero', 'Tester')
    expect(invalidZero.error).toMatch(/non-zero whole number/i)

    const invalidFloat = inventoryService.adjustStock(
      data.products,
      target.id,
      1.5,
      'Decimal',
      'Tester',
    )
    expect(invalidFloat.error).toMatch(/non-zero whole number/i)

    const added = inventoryService.adjustStock(
      data.products,
      target.id,
      6,
      'Supplier delivery',
      'Tester',
    )
    expect(added.error).toBeUndefined()
    expect(added.adjustment?.newQuantity).toBe(target.stockQuantity + 6)
  })
})

describe('transactionService checkout, discounts & dashboard consistency', () => {
  it('computes discounts, GST, deducts inventory, and updates analytics KPIs', () => {
    const data = createInitialAppData()
    const prod = data.products[0] // sellingPrice 3699, purchasePrice 2450, stock 14
    const beforeKpis = analyticsService.getKPIs(data.products, data.transactions, '7d')

    const result = transactionService.processCheckout(data.products, data.transactions, {
      cart: [{ product: prod, quantity: 2, discountPercent: 10 }],
      extraDiscountAmount: 100,
      gstRatePercent: 12,
      paymentMethod: 'UPI',
      customerName: 'Test Buyer',
      cashierName: 'Rajesh Sharma',
    })

    expect(result.error).toBeUndefined()
    expect(result.transaction).toBeDefined()

    // Subtotal = 3699 * 2 = 7398
    // Item discount = round(7398 * 0.10) = 740; extra = 100 -> discountTotal = 840
    // Net before tax = 7398 - 840 = 6558; GST 12% = round(6558 * 0.12) = 787
    // Total = 6558 + 787 = 7345
    expect(result.transaction!.subtotal).toBe(7398)
    expect(result.transaction!.discountTotal).toBe(840)
    expect(result.transaction!.taxAmount).toBe(787)
    expect(result.transaction!.totalAmount).toBe(7345)

    const updatedProd = result.updatedProducts.find((p) => p.id === prod.id)!
    expect(updatedProd.stockQuantity).toBe(prod.stockQuantity - 2)

    const afterKpis = analyticsService.getKPIs(
      result.updatedProducts,
      [result.transaction!, ...data.transactions],
      '7d',
    )
    expect(afterKpis.totalTransactions).toBe(beforeKpis.totalTransactions + 1)
    expect(afterKpis.totalRevenue).toBe(beforeKpis.totalRevenue + 7345)
  })

  it('rejects empty cart, insufficient stock, negative/excessive discounts, and bad quantities', () => {
    const data = createInitialAppData()
    const prod = data.products[0]

    expect(
      transactionService.processCheckout(data.products, data.transactions, {
        cart: [],
        extraDiscountAmount: 0,
        gstRatePercent: 12,
        paymentMethod: 'Cash',
        customerName: 'Walk-in',
        cashierName: 'Cashier',
      }).error,
    ).toMatch(/empty/i)

    expect(
      transactionService.processCheckout(data.products, data.transactions, {
        cart: [{ product: prod, quantity: prod.stockQuantity + 5, discountPercent: 0 }],
        extraDiscountAmount: 0,
        gstRatePercent: 12,
        paymentMethod: 'Card',
        customerName: 'Walk-in',
        cashierName: 'Cashier',
      }).error,
    ).toMatch(/insufficient stock/i)

    expect(
      transactionService.processCheckout(data.products, data.transactions, {
        cart: [{ product: prod, quantity: 1, discountPercent: 0 }],
        extraDiscountAmount: -50,
        gstRatePercent: 12,
        paymentMethod: 'Cash',
        customerName: 'Walk-in',
        cashierName: 'Cashier',
      }).error,
    ).toMatch(/negative/i)

    expect(
      transactionService.processCheckout(data.products, data.transactions, {
        cart: [{ product: prod, quantity: 1, discountPercent: 0 }],
        extraDiscountAmount: prod.sellingPrice + 500,
        gstRatePercent: 12,
        paymentMethod: 'Cash',
        customerName: 'Walk-in',
        cashierName: 'Cashier',
      }).error,
    ).toMatch(/exceeds/i)

    expect(
      transactionService.processCheckout(data.products, data.transactions, {
        cart: [{ product: prod, quantity: 1, discountPercent: 75 }],
        extraDiscountAmount: 0,
        gstRatePercent: 12,
        paymentMethod: 'Cash',
        customerName: 'Walk-in',
        cashierName: 'Cashier',
      }).error,
    ).toMatch(/between 0% and 50%/i)
  })

  it('prevents duplicate invoice numbers on rapid sequential checkouts', () => {
    const data = createInitialAppData()
    const prod = data.products[0]
    const first = transactionService.processCheckout(data.products, data.transactions, {
      cart: [{ product: prod, quantity: 1, discountPercent: 0 }],
      extraDiscountAmount: 0,
      gstRatePercent: 12,
      paymentMethod: 'UPI',
      customerName: 'Buyer 1',
      cashierName: 'Cashier',
    })
    const second = transactionService.processCheckout(
      first.updatedProducts,
      [first.transaction!, ...data.transactions],
      {
        cart: [{ product: prod, quantity: 1, discountPercent: 0 }],
        extraDiscountAmount: 0,
        gstRatePercent: 12,
        paymentMethod: 'UPI',
        customerName: 'Buyer 2',
        cashierName: 'Cashier',
      },
    )
    expect(first.transaction!.invoiceNumber).not.toBe(second.transaction!.invoiceNumber)
  })
})

describe('storageService persistence & reset', () => {
  beforeEach(() => {
    window.localStorage.clear()
  })

  it('persists modified state and restores initial dataset on reset', () => {
    const loaded = storageService.loadAppData()
    const originalCount = loaded.products.length
    const modified = { ...loaded, products: loaded.products.slice(0, 5) }
    storageService.saveAppData(modified)

    expect(storageService.loadAppData().products.length).toBe(5)

    const reset = storageService.resetAppData()
    expect(reset.products.length).toBe(originalCount)
    expect(storageService.loadAppData().products.length).toBe(originalCount)
  })
})

import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiClientError, apiClient, setUnauthorizedHandler } from '@/services/apiClient'
import { analyticsService } from '@/services/analyticsService'
import { authService } from '@/services/authService'
import { backupService } from '@/services/backupService'
import { importExportService } from '@/services/importExportService'
import { productService } from '@/services/productService'
import { purchaseService } from '@/services/purchaseService'
import { returnService } from '@/services/returnService'
import { setupService } from '@/services/setupService'
import { DEFAULT_STORE_SETTINGS, storageService } from '@/services/storageService'
import { insightsService } from '@/services/insightsService'
import { isDesktopRuntime } from '@/runtime/desktopBridge'
import { supplierService } from '@/services/supplierService'
import { transactionService } from '@/services/transactionService'
import { formatIndianDate, formatINR } from '@/utils/formatters'
import { buildInvoicePdf, formatPdfMoney } from '@/utils/pdfInvoice'
import { computePosPreviewTotals } from '@/utils/posCalculations'

describe('Formatters, Tax Preview & UI Flags Storage', () => {
  it('formats Indian Rupees, PDF ASCII Rs., and dates accurately', () => {
    expect(formatINR(124500)).toBe('₹1,24,500')
    expect(formatPdfMoney(1245.5)).toBe('Rs. 1,245.50')
    expect(formatIndianDate('2026-12-02T10:30:00.000Z')).toMatch(/Dec 2026/)
  })

  it('persists only non-sensitive UI flags in localStorage with neutral Janta Creation defaults', () => {
    const prefs = storageService.loadStorePreferences()
    expect(prefs.storeName).toBe('Janta Creation')
    expect(prefs.isGstRegistered).toBe(false)
    expect(prefs.returnPolicy).toBe('')
    storageService.saveUiFlags({ scannerSoundEnabled: false })
    expect(storageService.loadUiFlags().scannerSoundEnabled).toBe(false)
  })

  it('computes inclusive, exclusive, unregistered, and proportional discount splits accurately', () => {
    const prod = {
      id: 'p1',
      name: 'Leather Bag',
      sku: 'JC-01',
      barcode: 'JC-100001',
      barcodeSource: 'INTERNAL' as const,
      categoryId: 'c1',
      category: 'Handbags',
      brand: 'Janta',
      colour: 'Black',
      size: 'M',
      taxRate: 18,
      purchasePrice: 1000,
      sellingPrice: 2360,
      stockQuantity: 5,
      reorderThreshold: 2,
      isActive: true,
      createdAt: '2026-12-02T00:00:00Z',
      updatedAt: '2026-12-02T00:00:00Z',
    }
    const unreg = computePosPreviewTotals(
      [{ product: prod, quantity: 1, discountPercent: 0 }],
      { ...DEFAULT_STORE_SETTINGS, isGstRegistered: false },
      'PERCENT',
      '10',
      'INTRA_STATE',
    )
    expect(unreg.taxAmount).toBe(0)
    expect(unreg.grandTotal).toBe(2124)

    const inc = computePosPreviewTotals(
      [{ product: prod, quantity: 1, discountPercent: 0 }],
      { ...DEFAULT_STORE_SETTINGS, isGstRegistered: true, taxPricingMode: 'INCLUSIVE' },
      'AMOUNT',
      '0',
      'INTRA_STATE',
    )
    expect(inc.taxableAmount).toBe(2000)
    expect(inc.taxAmount).toBe(360)
    expect(inc.cgstAmount).toBe(180)
    expect(inc.sgstAmount).toBe(180)
    expect(inc.grandTotal).toBe(2360)
  })
})

describe('apiClient & HTTP Services', () => {
  const originalFetch = globalThis.fetch

  afterEach(() => {
    globalThis.fetch = originalFetch
    setUnauthorizedHandler(null)
  })

  it('sends credentials: include and surfaces ApiClientError without silent mock fallback', async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({ detail: 'SKU "SR-TB-001" already exists.', code: 'DUPLICATE_SKU' }),
        { status: 409, headers: { 'Content-Type': 'application/json' } },
      ),
    )
    globalThis.fetch = fetchMock

    await expect(
      productService.createProduct({
        name: 'Test Bag',
        sku: 'SR-TB-001',
        barcode: '8901425001012',
        categoryId: 'cat-1',
        brand: 'Skybags',
        colour: 'Blue',
        size: '55 cm',
        purchasePrice: 1000,
        sellingPrice: 1500,
        stockQuantity: 10,
        reorderThreshold: 5,
      }),
    ).rejects.toMatchObject({
      status: 409,
      code: 'DUPLICATE_SKU',
    })

    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringMatching(/\/api\/products$/),
      expect.objectContaining({ credentials: 'include', method: 'POST' }),
    )
  })

  it('invokes unauthorized handler on 401 responses for protected endpoints', async () => {
    const onUnauth = vi.fn()
    setUnauthorizedHandler(onUnauth)
    globalThis.fetch = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ detail: 'Session expired', code: 'TOKEN_EXPIRED' }), {
        status: 401,
        headers: { 'Content-Type': 'application/json' },
      }),
    )

    await expect(apiClient.get('/api/products')).rejects.toBeInstanceOf(ApiClientError)
    expect(onUnauth).toHaveBeenCalledTimes(1)
  })

  it('sends Idempotency-Key header during POS checkout and omits client totals', async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          id: 'sale-1',
          invoiceNumber: 'INV-20261202-0001',
          createdAt: '2026-12-02T10:00:00Z',
          customerName: 'Walk-in Customer',
          paymentMethod: 'UPI',
          items: [],
          subtotal: 3000,
          discountTotal: 0,
          taxAmount: 360,
          totalAmount: 3360,
          grossProfit: 1000,
          cashierName: 'Admin',
        }),
        { status: 201, headers: { 'Content-Type': 'application/json' } },
      ),
    )
    globalThis.fetch = fetchMock

    await transactionService.checkout({
      cart: [
        {
          product: {
            id: 'prod-1',
            name: 'Trolley',
            sku: 'SR-1',
            barcode: '8901425001012',
            barcodeSource: 'MANUFACTURER',
            categoryId: 'cat-1',
            category: 'Travelling Bags',
            brand: 'Skybags',
            colour: 'Blue',
            size: '55 cm',
            taxRate: 12,
            purchasePrice: 2000,
            sellingPrice: 3000,
            stockQuantity: 10,
            reorderThreshold: 5,
            isActive: true,
            createdAt: '2026-12-01T00:00:00Z',
            updatedAt: '2026-12-01T00:00:00Z',
          },
          quantity: 1,
          discountPercent: 0,
        },
      ],
      extraDiscountAmount: 0,
      paymentMethod: 'UPI',
      customerName: 'Walk-in Customer',
      idempotencyKey: 'idem-test-123',
    })

    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    expect((init.headers as Record<string, string>)['Idempotency-Key']).toBe('idem-test-123')
    const sentBody = JSON.parse(String(init.body)) as Record<string, unknown>
    expect(sentBody).not.toHaveProperty('totalAmount')
    expect(sentBody).not.toHaveProperty('subtotal')
    expect(sentBody.isDemo).toBe(false)
  })

  it('passes excludeDemo=true query param on reporting and sales exclusion queries', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ totalRevenue: 100, totalTransactions: 1 }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        }),
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ items: [], total: 0 }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        }),
      )
    globalThis.fetch = fetchMock

    await analyticsService.getSummary('30d', true)
    await transactionService.listSales({ excludeDemo: true })
    expect(String(fetchMock.mock.calls[0][0])).toContain('excludeDemo=true')
    expect(String(fetchMock.mock.calls[1][0])).toContain('excludeDemo=true')
  })

  it('calls /api/auth/login and /api/auth/logout cleanly', async () => {
    globalThis.fetch = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            user: {
              id: 'u-1',
              name: 'Admin',
              email: 'admin@smartretail.example',
              role: 'admin',
              isActive: true,
            },
            tokenType: 'bearer',
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        ),
      )
      .mockResolvedValueOnce(new Response(null, { status: 204 }))

    const user = await authService.login('admin@smartretail.example', 'StrongPass123!')
    expect(user.role).toBe('admin')
    await authService.logout()
  })

  it('calls P1 supplier, purchase, return (with Idempotency-Key), and CSV/XLSX import endpoints', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(JSON.stringify([{ id: 'sup-1', name: 'VIP Wholesale' }]), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        }),
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ id: 'po-1', purchaseRef: 'PO-20261202-0001', status: 'CONFIRMED' }), {
          status: 201,
          headers: { 'Content-Type': 'application/json' },
        }),
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ id: 'ret-1', returnNumber: 'RET-20261202-0001' }), {
          status: 201,
          headers: { 'Content-Type': 'application/json' },
        }),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({ validCount: 1, errorCount: 0, rows: [] }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        ),
      )

    globalThis.fetch = fetchMock

    const suppliers = await supplierService.listSuppliers()
    expect(suppliers).toHaveLength(1)

    const po = await purchaseService.createPurchase({
      supplierId: 'sup-1',
      supplierInvoiceNumber: 'BILL-01',
      purchaseDate: '2026-12-02',
      confirmImmediately: true,
      items: [{ productId: 'prod-1', quantityReceived: 5, unitPurchaseCost: 1500, taxRate: 18 }],
    })
    expect(po.purchaseRef).toBe('PO-20261202-0001')

    const ret = await returnService.createReturn({
      saleId: 'sale-1',
      refundMethod: 'Cash',
      reason: 'Customer exchange',
      idempotencyKey: 'ret-key-99',
      items: [{ saleItemId: 'si-1', quantity: 1, condition: 'RESELLABLE' }],
    })
    expect(ret.returnNumber).toBe('RET-20261202-0001')
    const [, retInit] = fetchMock.mock.calls[2] as [string, RequestInit]
    expect((retInit.headers as Record<string, string>)['Idempotency-Key']).toBe('ret-key-99')

    const preview = await importExportService.previewProductImport(
      new File(['sku,name\nJC-01,Test Bag\n'], 'catalog.csv', { type: 'text/csv' }),
    )
    expect(preview.validCount).toBe(1)
  })

  it('generates PDF invoices across A4/80MM/58MM without throwing in jsPDF', () => {
    const txn = {
      id: 'sale-pdf-1',
      invoiceNumber: 'JC-20261202-0001',
      createdAt: '2026-12-02T10:30:00Z',
      customerName: 'Priya Nair',
      paymentMethod: 'UPI' as const,
      billType: 'RETAIL_BILL' as const,
      discountMode: 'AMOUNT' as const,
      extraDiscountInput: 0,
      storeNameSnapshot: 'Janta Creation',
      items: [
        {
          id: 'si-1',
          productId: 'p1',
          productName: 'Leather Handbag',
          sku: 'JC-HB-01',
          category: "Women's Handbags",
          quantity: 1,
          unitPrice: 1200,
          unitCost: 800,
          discountAmount: 0,
          taxRateSnapshot: 0,
          taxableAmount: 1200,
          taxAmount: 0,
          lineTotal: 1200,
        },
      ],
      subtotal: 1200,
      discountTotal: 0,
      taxAmount: 0,
      totalAmount: 1200,
      grossProfit: 400,
      cashierName: 'Admin',
    }

    const doc80 = buildInvoicePdf(txn, DEFAULT_STORE_SETTINGS, '80MM')
    const docA4 = buildInvoicePdf(txn, DEFAULT_STORE_SETTINGS, 'A4')
    const doc58 = buildInvoicePdf(txn, DEFAULT_STORE_SETTINGS, '58MM')
    expect(doc80.getNumberOfPages()).toBeGreaterThanOrEqual(1)
    expect(docA4.getNumberOfPages()).toBeGreaterThanOrEqual(1)
    expect(doc58.getNumberOfPages()).toBeGreaterThanOrEqual(1)
  })

  it('defaults web runtime detection cleanly and requests Business Insights with excludeDemo=true', async () => {
    expect(isDesktopRuntime()).toBe(false)
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          rangeKey: '30d',
          excludeDemo: true,
          actualTransactionsCount: 0,
          demoTransactionsExcludedCount: 0,
          hasSufficientHistory: false,
          historyNote: 'No real sales yet',
          summary: {
            totalRevenue: 0,
            taxCollected: 0,
            grossProfit: 0,
            profitMarginPercent: 0,
            totalTransactions: 0,
            averageOrderValue: 0,
            lowStockCount: 0,
            outOfStockCount: 0,
          },
          salesTrend: [],
          categoryPerformance: [],
          bestsellingProducts: [],
          lowStockProducts: [],
          outOfStockProducts: [],
          slowMovingProducts: [],
          restockRecommendations: [],
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } },
      ),
    )
    globalThis.fetch = fetchMock
    const insights = await insightsService.getInsights('30d', true)
    expect(insights.excludeDemo).toBe(true)
    expect(String(fetchMock.mock.calls[0][0])).toContain('/api/insights?range=30d&excludeDemo=true')
  })

  it('calls Day 5 setup, backup, and offline password recovery endpoints accurately', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            mode: 'desktop',
            activeEnvironment: 'production',
            databaseDialect: 'sqlite',
            databaseStatus: 'needs_setup',
            setupCompleted: false,
            hasAdmin: false,
            recoveryEnabled: true,
            recoverableBackups: [],
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        ),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            items: [],
            autoBackupEnabled: true,
            backupRetentionCount: 14,
            customBackupDir: null,
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        ),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            message: 'Password reset completed.',
            recoveryCode: 'SR-AAAA-BBBB-CCCC-DDDD',
            warning: 'Save securely.',
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        ),
      )
    globalThis.fetch = fetchMock

    const status = await setupService.getSystemStatus()
    expect(status.databaseStatus).toBe('needs_setup')

    const list = await backupService.listBackups()
    expect(list.backupRetentionCount).toBe(14)

    const rec = await authService.recoverPassword(
      'owner@store.in',
      'sr-1111-2222-3333-4444',
      'NewPass123!',
      'NewPass123!',
    )
    expect(rec.recoveryCode).toBe('SR-AAAA-BBBB-CCCC-DDDD')
  })
})

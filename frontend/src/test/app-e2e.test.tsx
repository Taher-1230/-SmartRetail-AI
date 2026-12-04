import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import App from '@/App'

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

function createBackendFetchMock(options?: { role?: 'admin' | 'employee' }) {
  let loggedIn = false
  const customerRecords: Record<string, unknown>[] = []
  const role = options?.role ?? 'admin'
  const user = {
    id: 'usr-1',
    name: role === 'admin' ? 'Rajesh Sharma' : 'Amit Verma',
    email: role === 'admin' ? 'admin@smartretail.example' : 'employee@smartretail.example',
    role,
    isActive: true,
    isDemo: false,
    createdAt: '2026-12-01T00:00:00Z',
  }

  const categories = [
    {
      id: 'cat-1',
      name: 'Travelling Bags',
      description: 'Trolleys and luggage',
      createdAt: '2026-12-01T00:00:00Z',
    },
  ]

  let products = [
    {
      id: 'prod-1',
      name: 'Skyline Hardside Cabin Trolley',
      sku: 'SR-TB-001',
      barcode: '8901425001012',
      barcodeSource: 'MANUFACTURER' as 'INTERNAL' | 'MANUFACTURER',
      categoryId: 'cat-1',
      category: 'Travelling Bags',
      brand: 'Skybags',
      colour: 'Midnight Blue',
      size: '55 cm',
      hsnCode: '42021220' as string | null,
      taxRate: 12,
      taxModeOverride: null as 'EXCLUSIVE' | 'INCLUSIVE' | null,
      imageUrl: null as string | null,
      purchasePrice: 2450,
      sellingPrice: 3699,
      stockQuantity: 10,
      reorderThreshold: 5,
      isActive: true,
      isDemo: true,
      createdAt: '2026-12-01T00:00:00Z',
      updatedAt: '2026-12-01T00:00:00Z',
    },
  ]

  let sales = [
    {
      id: 'sale-0',
      invoiceNumber: 'INV-20261201-0001',
      createdAt: '2026-12-01T10:00:00Z',
      customerName: 'Aarav Mehta',
      paymentMethod: 'UPI',
      billType: 'LEGACY_DEMO',
      discountMode: 'AMOUNT',
      extraDiscountInput: 0,
      items: [
        {
          id: 'si-0',
          productId: 'prod-1',
          productName: 'Skyline Hardside Cabin Trolley',
          sku: 'SR-TB-001',
          category: 'Travelling Bags',
          quantity: 1,
          unitPrice: 3699,
          unitCost: 2450,
          discountAmount: 0,
          lineTotal: 3699,
        },
      ],
      subtotal: 3699,
      discountTotal: 0,
      taxAmount: 444,
      totalAmount: 4143,
      grossProfit: 1249,
      cashierName: user.name,
      isDemo: true,
    },
  ]

  const movements: Array<Record<string, unknown>> = []
  let suppliers = [
    {
      id: 'sup-1',
      name: 'Bombay Travel Goods',
      contactPerson: 'Suresh Shah',
      phone: '9820012345',
      email: null as string | null,
      address: 'Crawford Market, Mumbai',
      gstin: null as string | null,
      isActive: true,
      createdAt: '2026-12-01T00:00:00Z',
    },
  ]
  let purchases = [
    {
      id: 'po-1',
      purchaseRef: 'PO-20261202-0001',
      supplierId: 'sup-1',
      supplierName: 'Bombay Travel Goods',
      supplierInvoiceNumber: 'BTG-101',
      purchaseDate: '2026-12-02',
      status: 'DRAFT',
      notes: null as string | null,
      subtotal: 12250,
      taxAmount: 0,
      totalCost: 12250,
      confirmedAt: null as string | null,
      createdAt: '2026-12-02T09:00:00Z',
      items: [
        {
          id: 'pi-1',
          productId: 'prod-1',
          productName: 'Skyline Hardside Cabin Trolley',
          sku: 'SR-TB-001',
          quantityReceived: 5,
          unitPurchaseCost: 2450,
          taxRate: 0,
          lineTotal: 12250,
        },
      ],
    },
  ]
  const returns: Array<Record<string, unknown>> = []

  return vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input))
    const path = url.pathname
    const method = (init?.method ?? 'GET').toUpperCase()

    if (path === '/api/auth/login' && method === 'POST') {
      const body = JSON.parse(String(init?.body)) as { email: string; password: string }
      if (body.password !== 'ValidPass123!') {
        return jsonResponse({ detail: 'Invalid email or password.', code: 'INVALID_CREDENTIALS' }, 401)
      }
      loggedIn = true
      return jsonResponse({ user, tokenType: 'bearer' })
    }

    if (path === '/api/auth/logout' && method === 'POST') {
      loggedIn = false
      return new Response(null, { status: 204 })
    }

    if (!loggedIn) {
      return jsonResponse({ detail: 'Authentication required.', code: 'UNAUTHORIZED' }, 401)
    }

    if (path === '/api/auth/me') return jsonResponse(user)
    if (path === '/api/store-settings' && method === 'GET') {
      return jsonResponse({
        id: 'store-1',
        storeName: 'Janta Creation',
        ownerName: '',
        logoDataUrl: null,
        address: '',
        cityStatePin: '',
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
        defaultReorderThreshold: 5,
        invoiceFooter: '',
        returnPolicy: '',
        updatedAt: '2026-12-02T00:00:00Z',
      })
    }
    if (path === '/api/categories' && method === 'GET') return jsonResponse(categories)
    if (path === '/api/users' && method === 'GET') return jsonResponse([user])
    if (path === '/api/customers' && method === 'GET') return jsonResponse(customerRecords)
    if (path === '/api/customers' && method === 'POST') {
      const profile = JSON.parse(String(init?.body ?? '{}')) as Record<string, unknown>
      const saved = { ...profile, id: 'customer-fixture', reference: 'CUS-20261204-0001', creditPolicy: 'DISABLED', creditLimit: null, isActive: true }
      customerRecords.push(saved)
      return jsonResponse(saved, 201)
    }

    if (path === '/api/inventory' && method === 'GET') {
      const totalUnits = products.reduce((s, p) => s + p.stockQuantity, 0)
      return jsonResponse({
        summary: {
          totalUnits,
          costValue: products.reduce((s, p) => s + p.stockQuantity * p.purchasePrice, 0),
          retailValue: products.reduce((s, p) => s + p.stockQuantity * p.sellingPrice, 0),
          lowStockCount: products.filter((p) => p.stockQuantity > 0 && p.stockQuantity <= p.reorderThreshold).length,
          outOfStockCount: products.filter((p) => p.stockQuantity === 0).length,
          healthyStockCount: products.filter((p) => p.stockQuantity > p.reorderThreshold).length,
        },
        items: products,
      })
    }

    if (path === '/api/inventory/movements' && method === 'GET') {
      return jsonResponse(movements)
    }

    if (path === '/api/inventory/adjust' && method === 'POST') {
      const body = JSON.parse(String(init?.body)) as {
        productId: string
        quantityChange: number
        reason: string
      }
      const target = products.find((p) => p.id === body.productId)!
      const nextQty = target.stockQuantity + body.quantityChange
      if (nextQty < 0) {
        return jsonResponse(
          { detail: `Adjustment rejected: stock cannot become negative (available: ${target.stockQuantity}).`, code: 'NEGATIVE_STOCK' },
          409,
        )
      }
      const prev = target.stockQuantity
      target.stockQuantity = nextQty
      const movement = {
        id: `mov-${movements.length + 1}`,
        productId: target.id,
        productName: target.name,
        sku: target.sku,
        adjustedBy: user.name,
        movementType: body.quantityChange > 0 ? 'RESTOCK' : 'ADJUSTMENT',
        previousQuantity: prev,
        quantityChange: body.quantityChange,
        newQuantity: nextQty,
        reason: body.reason,
        createdAt: new Date().toISOString(),
      }
      movements.unshift(movement)
      return jsonResponse({ adjustment: movement, product: target }, 201)
    }

    if (path.startsWith('/api/products/barcode/') && method === 'GET') {
      const code = decodeURIComponent(path.split('/').pop() ?? '')
      const found = products.find((p) => p.barcode === code || p.sku === code)
      if (!found) return jsonResponse({ detail: `No active product matched "${code}".`, code: 'PRODUCT_NOT_FOUND' }, 404)
      return jsonResponse(found)
    }

    if (path === '/api/products' && method === 'GET') {
      return jsonResponse({ items: products, total: products.length })
    }

    if (path === '/api/products' && method === 'POST') {
      const body = JSON.parse(String(init?.body)) as Record<string, unknown>
      if (products.some((p) => p.sku === body.sku)) {
        return jsonResponse({ detail: `SKU "${String(body.sku)}" already exists.`, code: 'DUPLICATE_SKU' }, 409)
      }
      const created = {
        id: `prod-${products.length + 1}`,
        name: String(body.name),
        sku: String(body.sku),
        barcode: String(body.barcode),
        barcodeSource: ((body.barcodeSource as 'INTERNAL' | 'MANUFACTURER' | undefined) ?? 'INTERNAL'),
        categoryId: String(body.categoryId),
        category: 'Travelling Bags',
        brand: String(body.brand),
        colour: String(body.colour),
        size: String(body.size),
        hsnCode: (body.hsnCode as string | null | undefined) ?? null,
        taxRate: Number(body.taxRate ?? 0),
        taxModeOverride: null,
        imageUrl: null,
        purchasePrice: Number(body.purchasePrice),
        sellingPrice: Number(body.sellingPrice),
        stockQuantity: Number(body.stockQuantity),
        reorderThreshold: Number(body.reorderThreshold),
        isActive: true,
        isDemo: false,
        createdAt: new Date().toISOString(),
        updatedAt: new Date().toISOString(),
      }
      products = [created, ...products]
      return jsonResponse(created, 201)
    }

    if (path === '/api/sales' && method === 'GET') {
      const q = (url.searchParams.get('q') ?? '').toLowerCase()
      const filtered = q
        ? sales.filter(
            (s) =>
              s.invoiceNumber.toLowerCase().includes(q) ||
              s.customerName.toLowerCase().includes(q),
          )
        : sales
      return jsonResponse({ items: filtered, total: filtered.length })
    }

    if (path === '/api/sales' && method === 'POST') {
      const body = JSON.parse(String(init?.body)) as {
        customerName: string
        paymentMethod: 'Cash' | 'UPI' | 'Card'
        extraDiscountAmount: number
        items: Array<{ productId: string; quantity: number; discountPercent: number }>
      }
      const line = body.items[0]
      const target = products.find((p) => p.id === line.productId)!
      if (line.quantity > target.stockQuantity) {
        return jsonResponse({ detail: 'Insufficient stock', code: 'INSUFFICIENT_STOCK' }, 409)
      }
      target.stockQuantity -= line.quantity
      const createdSale = {
        id: `sale-${sales.length + 1}`,
        invoiceNumber: `JC-20261202-000${sales.length + 1}`,
        createdAt: new Date().toISOString(),
        customerName: body.customerName || 'Walk-in Customer',
        paymentMethod: body.paymentMethod,
        billType: 'RETAIL_BILL',
        discountMode: 'AMOUNT',
        extraDiscountInput: body.extraDiscountAmount ?? 0,
        taxSupplyType: 'INTRA_STATE',
        taxPricingModeSnapshot: 'EXCLUSIVE',
        storeNameSnapshot: 'Janta Creation',
        items: [
          {
            id: `si-${sales.length + 1}`,
            productId: target.id,
            productName: target.name,
            sku: target.sku,
            category: target.category,
            quantity: line.quantity,
            unitPrice: target.sellingPrice,
            unitCost: target.purchasePrice,
            discountAmount: 0,
            lineTotal: target.sellingPrice * line.quantity,
          },
        ],
        subtotal: target.sellingPrice * line.quantity,
        discountTotal: body.extraDiscountAmount,
        taxAmount: Math.round((target.sellingPrice * line.quantity - body.extraDiscountAmount) * 0.12),
        totalAmount:
          target.sellingPrice * line.quantity -
          body.extraDiscountAmount +
          Math.round((target.sellingPrice * line.quantity - body.extraDiscountAmount) * 0.12),
        grossProfit: (target.sellingPrice - target.purchasePrice) * line.quantity - body.extraDiscountAmount,
        cashierName: user.name,
        isDemo: false,
      }
      sales = [createdSale, ...sales]
      return jsonResponse(createdSale, 201)
    }

    if (path === '/api/dashboard/summary') {
      const revenue = sales.reduce((s, t) => s + t.totalAmount, 0)
      const profit = sales.reduce((s, t) => s + t.grossProfit, 0)
      return jsonResponse({
        totalRevenue: revenue,
        grossProfit: profit,
        profitMarginPercent: 30,
        totalTransactions: sales.length,
        averageOrderValue: Math.round(revenue / Math.max(1, sales.length)),
        lowStockCount: 0,
        outOfStockCount: 0,
      })
    }

    if (path === '/api/dashboard/revenue') {
      return jsonResponse([{ dateKey: '2026-12-02', label: '02 Dec', revenue: 4143, profit: 1249, transactions: 1 }])
    }

    if (path === '/api/dashboard/categories') {
      return jsonResponse([{ category: 'Travelling Bags', revenue: 3699, unitsSold: 1 }])
    }

    if (path === '/api/dashboard/top-products') {
      return jsonResponse([
        {
          productId: 'prod-1',
          productName: 'Skyline Hardside Cabin Trolley',
          sku: 'SR-TB-001',
          category: 'Travelling Bags',
          unitsSold: 1,
          revenue: 3699,
        },
      ])
    }

    if (path === '/api/suppliers' && method === 'GET') {
      return jsonResponse(suppliers)
    }

    if (path === '/api/suppliers' && method === 'POST') {
      const body = JSON.parse(String(init?.body)) as Record<string, unknown>
      const created = {
        id: `sup-${suppliers.length + 1}`,
        name: String(body.name),
        contactPerson: String(body.contactPerson ?? ''),
        phone: String(body.phone ?? ''),
        email: (body.email as string | null) ?? null,
        address: String(body.address ?? ''),
        gstin: (body.gstin as string | null) ?? null,
        isActive: true,
        createdAt: new Date().toISOString(),
      }
      suppliers = [created, ...suppliers]
      return jsonResponse(created, 201)
    }

    if (path === '/api/purchases' && method === 'GET') {
      return jsonResponse(purchases)
    }

    if (path === '/api/purchases/po-1/confirm' && method === 'POST') {
      purchases = purchases.map((po) =>
        po.id === 'po-1' ? { ...po, status: 'CONFIRMED', confirmedAt: new Date().toISOString() } : po,
      )
      products = products.map((p) => (p.id === 'prod-1' ? { ...p, stockQuantity: p.stockQuantity + 5 } : p))
      return jsonResponse(purchases[0])
    }

    if (path === '/api/returns' && method === 'GET') {
      return jsonResponse(returns)
    }

    if (path.startsWith('/api/returns/by-invoice/') && method === 'GET') {
      const inv = decodeURIComponent(path.split('/').pop() ?? '')
      const sale = sales.find((s) => s.invoiceNumber === inv)
      if (!sale) {
        return jsonResponse({ detail: 'Invoice not found', code: 'SALE_NOT_FOUND' }, 404)
      }
      return jsonResponse({
        saleId: sale.id,
        invoiceNumber: sale.invoiceNumber,
        createdAt: sale.createdAt,
        customerName: sale.customerName,
        paymentMethod: sale.paymentMethod,
        billType: sale.billType,
        items: sale.items.map((it) => ({
          saleItemId: it.id,
          productId: it.productId,
          productName: it.productName,
          sku: it.sku,
          soldQuantity: it.quantity,
          alreadyReturnedQuantity: 0,
          remainingReturnableQuantity: it.quantity,
          unitPrice: it.unitPrice,
          taxRateSnapshot: 0,
          lineTotal: it.lineTotal,
        })),
      })
    }

    if (path === '/api/insights' && method === 'GET') {
      return jsonResponse({
        rangeKey: '30d',
        excludeDemo: true,
        actualTransactionsCount: 1,
        demoTransactionsExcludedCount: 1,
        hasSufficientHistory: false,
        historyNote: 'Computed strictly from 1 actual transaction(s); 1 demo/test record(s) excluded.',
        summary: {
          totalRevenue: 1000,
          taxCollected: 0,
          grossProfit: 400,
          profitMarginPercent: 40,
          totalTransactions: 1,
          averageOrderValue: 1000,
          lowStockCount: 0,
          outOfStockCount: 0,
        },
        salesTrend: [{ dateKey: '2026-12-02', label: '02 Dec', revenue: 1000, profit: 400, transactions: 1 }],
        categoryPerformance: [{ category: 'Travelling Bags', revenue: 1000, unitsSold: 1 }],
        bestsellingProducts: [
          {
            productId: 'prod-1',
            productName: 'Skyline Hardside Cabin Trolley',
            sku: 'SR-TB-001',
            category: 'Travelling Bags',
            unitsSold: 1,
            revenue: 1000,
          },
        ],
        lowStockProducts: [],
        outOfStockProducts: [],
        slowMovingProducts: [],
        restockRecommendations: [],
      })
    }

    return jsonResponse({ detail: 'Not found', code: 'NOT_FOUND' }, 404)
  })
}

describe('SmartRetail AI — Integrated Frontend E2E (Mocked FastAPI HTTP)', () => {
  const originalFetch = globalThis.fetch

  afterEach(() => {
    globalThis.fetch = originalFetch
    delete window.smartretailDesktop
  })

  it('creates and displays a customer under the Business navigation group', async () => {
    globalThis.fetch = createBackendFetchMock({ role: 'admin' })
    const user = userEvent.setup()
    render(<App />)
    await user.type(await screen.findByLabelText(/email address/i), 'admin@smartretail.example')
    await user.type(screen.getByLabelText(/password/i), 'ValidPass123!')
    await user.click(screen.getByRole('button', { name: /^sign in$/i }))
    const business = await screen.findByRole('group', { name: 'Business' })
    await user.click(within(business).getByRole('link', { name: 'Customers' }))
    await user.click(await screen.findByRole('button', { name: 'New customer' }))
    const form = within(await screen.findByRole('dialog', { name: 'New customer' }))
    await user.type(form.getByLabelText('Name'), 'Test Customer')
    await user.type(form.getByLabelText('Mobile number'), '9999900001')
    await user.click(form.getByRole('button', { name: 'Save customer' }))
    expect(await screen.findByRole('row', { name: /Test Customer/ })).toHaveTextContent('Credit disabled')
  })

  it('authenticates via /api/auth/login, loads dashboard/catalog/POS/inventory, executes checkout, and signs out', async () => {
    globalThis.fetch = createBackendFetchMock({ role: 'admin' })
    const user = userEvent.setup()
    const printSpy = vi.spyOn(window, 'print')

    render(<App />)

    // Lands on LoginPage after /api/auth/me returns 401
    expect(await screen.findByText(/sign in to store workspace/i)).toBeInTheDocument()

    // Invalid password displays backend error
    await user.type(screen.getByLabelText(/email address/i), 'admin@smartretail.example')
    await user.type(screen.getByLabelText(/password/i), 'WrongPass')
    await user.click(screen.getByRole('button', { name: /^sign in$/i }))
    expect(await screen.findByRole('alert')).toHaveTextContent(/invalid email or password/i)

    // Valid password signs in & loads Business Overview
    const passwordInput = screen.getByLabelText(/password/i)
    await user.clear(passwordInput)
    await user.type(passwordInput, 'ValidPass123!')
    await user.click(screen.getByRole('button', { name: /^sign in$/i }))

    expect(await screen.findByRole('heading', { name: /business overview/i })).toBeInTheDocument()
    expect(await screen.findByText('INV-20261201-0001')).toBeInTheDocument()

    // Navigate to POS, scan barcode, checkout, verify receipt & stock deduction
    await user.click(screen.getByRole('link', { name: /^pos billing$/i }))
    const barcodeInput = await screen.findByLabelText(/barcode or sku lookup/i)
    await user.type(barcodeInput, '8901425001012')
    await user.click(screen.getByRole('button', { name: /add by barcode/i }))

    expect(await screen.findByText(/current bill \(1 items\)/i)).toBeInTheDocument()
    // Repeated barcode scan increments cart qty to 2
    await user.type(barcodeInput, '8901425001012')
    await user.click(screen.getByRole('button', { name: /add by barcode/i }))
    expect(await screen.findByText(/current bill \(2 items\)/i)).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: /complete checkout/i }))
    const confirmDialog = await screen.findByRole('dialog')
    await user.click(within(confirmDialog).getByRole('button', { name: /^confirm/i }))

    const receiptDialog = await screen.findByRole('dialog')
    expect(within(receiptDialog).getByText(/ordinary retail bill/i)).toBeInTheDocument()
    const newInvoice = within(receiptDialog).getByText(/^(INV|JC)-\d{8}-\d{4}$/).textContent!
    await user.click(within(receiptDialog).getByRole('button', { name: /^print \(80mm\)$/i }))
    expect(printSpy).toHaveBeenCalledTimes(1)
    await user.click(within(receiptDialog).getByRole('button', { name: /^close$/i }))

    // Stock deducted from 10 -> 8
    const trolleyCard = screen.getByText('Skyline Hardside Cabin Trolley').closest('button')!
    expect(within(trolleyCard).getByText(/8 in stock/i)).toBeInTheDocument()

    // Transactions page shows newly created invoice
    await user.click(screen.getByRole('link', { name: /^transactions$/i }))
    expect(await screen.findByText(newInvoice)).toBeInTheDocument()

    // Sign out redirects to /login
    await user.click(screen.getByRole('button', { name: /user profile menu/i }))
    await user.click(screen.getByRole('button', { name: /sign out/i }))
    expect(await screen.findByText(/sign in to store workspace/i)).toBeInTheDocument()
  })

  it('hides admin-only Add Product & Deactivate controls for employee role', async () => {
    globalThis.fetch = createBackendFetchMock({ role: 'employee' })
    const user = userEvent.setup()

    render(<App />)
    await user.type(await screen.findByLabelText(/email address/i), 'employee@smartretail.example')
    await user.type(screen.getByLabelText(/password/i), 'ValidPass123!')
    await user.click(screen.getByRole('button', { name: /^sign in$/i }))

    await user.click(await screen.findByRole('link', { name: /^products$/i }))
    await waitFor(() => {
      expect(screen.getByText('Skyline Hardside Cabin Trolley')).toBeInTheDocument()
    })
    expect(screen.queryByRole('button', { name: /add product/i })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /deactivate/i })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /import csv\/xlsx/i })).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /^purchases$/i })).not.toBeInTheDocument()

    await user.click(screen.getByRole('link', { name: /^transactions$/i }))
    expect(await screen.findByText('INV-20261201-0001')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /process return/i })).not.toBeInTheDocument()
  })

  it('supports P1 Suppliers, Purchase confirmation, and Sales Return invoice lookup for admin', async () => {
    globalThis.fetch = createBackendFetchMock({ role: 'admin' })
    const user = userEvent.setup()

    render(<App />)
    await user.type(await screen.findByLabelText(/email address/i), 'admin@smartretail.example')
    await user.type(screen.getByLabelText(/password/i), 'ValidPass123!')
    await user.click(screen.getByRole('button', { name: /^sign in$/i }))

    await user.click(await screen.findByRole('link', { name: /^suppliers$/i }))
    expect(await screen.findByText('Bombay Travel Goods')).toBeInTheDocument()

    await user.click(screen.getByRole('link', { name: /^purchases$/i }))
    expect(await screen.findByText('PO-20261202-0001')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /confirm receipt/i }))
    expect(await screen.findByText('CONFIRMED')).toBeInTheDocument()

    await user.click(screen.getByRole('link', { name: /^transactions$/i }))
    await user.click(await screen.findByRole('button', { name: /process return/i }))
    const dialog = await screen.findByRole('dialog')
    const lookupInput = within(dialog).getByLabelText(/invoice number/i)
    await user.type(lookupInput, 'INV-20261201-0001')
    await user.click(within(dialog).getByRole('button', { name: /lookup/i }))
    expect(await within(dialog).findByText('Skyline Hardside Cabin Trolley')).toBeInTheDocument()
    await user.click(within(dialog).getByRole('button', { name: /^close$/i }))

    await user.click(screen.getByRole('link', { name: /^business insights$/i }))
    expect(await screen.findByRole('heading', { name: /business insights/i })).toBeInTheDocument()
    expect(await screen.findByText(/rule-based restocking alerts/i)).toBeInTheDocument()
    expect(screen.getByText(/insufficient genuine sales history/i)).toBeInTheDocument()
  })

  it('displays honest Database Setup Required screen in Desktop mode when unconfigured', async () => {
    window.smartretailDesktop = {
      isDesktop: true,
      getRuntimeInfo: vi.fn().mockResolvedValue({
        isDesktop: true,
        appName: 'SmartRetail',
        appVersion: '0.1.0',
        isPackaged: true,
        platform: 'win32',
        arch: 'x64',
        apiOrigin: 'http://127.0.0.1:59001',
        backendStatus: {
          phase: 'unconfigured',
          databaseStatus: 'unconfigured',
          port: 59001,
          apiOrigin: 'http://127.0.0.1:59001',
          errorMessage: null,
          logs: [],
        },
        dataDirectories: {
          bucket: 'app',
          root: 'C:\\Users\\Test\\AppData\\Local\\SmartRetail\\app',
          data: 'C:\\Users\\Test\\AppData\\Local\\SmartRetail\\app\\data',
          logs: 'C:\\Users\\Test\\AppData\\Local\\SmartRetail\\app\\logs',
          backups: 'C:\\Users\\Test\\AppData\\Local\\SmartRetail\\app\\backups',
          exports: 'C:\\Users\\Test\\AppData\\Local\\SmartRetail\\app\\exports',
        },
        preferences: {
          defaultReceiptPrinter: null,
          defaultBarcodePrinter: null,
          silentPrintEnabled: false,
        },
      }),
      onBackendStatus: () => () => {},
    }

    render(<App />)
    expect(await screen.findByText(/database setup required/i)).toBeInTheDocument()
    expect(screen.getByText(/SmartRetail\\app/i)).toBeInTheDocument()
    delete window.smartretailDesktop
  })

  it('renders 5-step Offline Store Setup Wizard when DesktopGate detects needs_setup', async () => {
    window.smartretailDesktop = {
      isDesktop: true,
      getRuntimeInfo: vi.fn().mockResolvedValue({
        isDesktop: true,
        appName: 'SmartRetail',
        appVersion: '0.2.0',
        isPackaged: true,
        platform: 'win32',
        arch: 'x64',
        activeEnvironment: 'production',
        apiOrigin: 'http://127.0.0.1:59002',
        backendStatus: {
          phase: 'ready',
          databaseStatus: 'needs_setup',
          activeEnvironment: 'production',
          port: 59002,
          apiOrigin: 'http://127.0.0.1:59002',
          errorMessage: null,
          logs: [],
        },
        dataDirectories: {
          bucket: 'app',
          root: 'C:\\Users\\Test\\AppData\\Local\\SmartRetail\\app',
          data: 'C:\\Users\\Test\\AppData\\Local\\SmartRetail\\app\\data',
          logs: 'C:\\Users\\Test\\AppData\\Local\\SmartRetail\\app\\logs',
          backups: 'C:\\Users\\Test\\AppData\\Local\\SmartRetail\\app\\backups',
          exports: 'C:\\Users\\Test\\AppData\\Local\\SmartRetail\\app\\exports',
        },
        preferences: {
          defaultReceiptPrinter: null,
          defaultBarcodePrinter: null,
          silentPrintEnabled: false,
        },
      }),
      onBackendStatus: () => () => {},
    }

    globalThis.fetch = vi.fn().mockResolvedValue(
      jsonResponse({
        mode: 'desktop',
        activeEnvironment: 'production',
        databaseDialect: 'sqlite',
        databaseStatus: 'needs_setup',
        setupCompleted: false,
        hasAdmin: false,
        recoveryEnabled: true,
        recoverableBackups: [],
      }),
    )

    try {
      render(<App />)
      expect(await screen.findByText(/smartretail offline store setup/i)).toBeInTheDocument()
      expect(screen.getByRole('button', { name: /set up real store/i })).toBeInTheDocument()
      expect(screen.getByRole('button', { name: /explore demo mode first/i })).toBeInTheDocument()
    } finally {
      delete window.smartretailDesktop
    }
  })

  it('renders Database Recovery Screen instead of silent empty DB when recovery_required', async () => {
    window.smartretailDesktop = {
      isDesktop: true,
      getRuntimeInfo: vi.fn().mockResolvedValue({
        isDesktop: true,
        appName: 'SmartRetail',
        appVersion: '0.2.0',
        isPackaged: true,
        platform: 'win32',
        arch: 'x64',
        activeEnvironment: 'production',
        apiOrigin: 'http://127.0.0.1:59003',
        backendStatus: {
          phase: 'ready',
          databaseStatus: 'recovery_required',
          activeEnvironment: 'production',
          port: 59003,
          apiOrigin: 'http://127.0.0.1:59003',
          errorMessage: null,
          logs: [],
        },
        dataDirectories: {
          bucket: 'app',
          root: 'C:\\Users\\Test\\AppData\\Local\\SmartRetail\\app',
          data: 'C:\\Users\\Test\\AppData\\Local\\SmartRetail\\app\\data',
          logs: 'C:\\Users\\Test\\AppData\\Local\\SmartRetail\\app\\logs',
          backups: 'C:\\Users\\Test\\AppData\\Local\\SmartRetail\\app\\backups',
          exports: 'C:\\Users\\Test\\AppData\\Local\\SmartRetail\\app\\exports',
        },
        preferences: {
          defaultReceiptPrinter: null,
          defaultBarcodePrinter: null,
          silentPrintEnabled: false,
        },
      }),
      onBackendStatus: () => () => {},
    }

    globalThis.fetch = vi.fn().mockResolvedValue(
      jsonResponse({
        mode: 'desktop',
        activeEnvironment: 'production',
        databaseDialect: 'sqlite',
        databaseStatus: 'recovery_required',
        setupCompleted: true,
        hasAdmin: true,
        errorCode: 'MISSING_INITIALIZED_DATABASE',
        message: 'Previously initialized SQLite database is missing.',
        recoveryEnabled: true,
        recoverableBackups: [
          {
            backupId: 'b1',
            filename: 'smartretail_production_20261204_100000_MANUAL.db',
            filePath: 'C:\\Users\\Test\\AppData\\Local\\SmartRetail\\app\\backups\\b1.db',
            createdAt: '2026-12-04T10:00:00Z',
            triggerType: 'MANUAL',
            environment: 'production',
            schemaVersion: '0005_day5_sqlite_and_offline_ops',
            sha256: 'abc',
            sizeBytes: 65536,
            checksumValid: true,
          },
        ],
      }),
    )

    try {
      render(<App />)
      expect(await screen.findByText(/database recovery required/i)).toBeInTheDocument()
      expect(screen.getByText(/MISSING_INITIALIZED_DATABASE/i)).toBeInTheDocument()
      expect(screen.getByText(/smartretail_production_20261204_100000_MANUAL\.db/i)).toBeInTheDocument()
    } finally {
      delete window.smartretailDesktop
    }
  })

  it('switches from Setup Wizard into Isolated Demo Mode, displays Demo Login & banner, and surfaces switch failures cleanly', async () => {
    const user = userEvent.setup()
    let activeEnv: 'production' | 'demo' = 'production'
    let loggedIn = false
    let currentPort = 59101

    const makeRuntimeInfo = () => ({
      isDesktop: true as const,
      appName: 'SmartRetail',
      appVersion: '0.2.1',
      isPackaged: true,
      platform: 'win32',
      arch: 'x64',
      activeEnvironment: activeEnv,
      apiOrigin: `http://127.0.0.1:${currentPort}`,
      backendStatus: {
        phase: 'ready' as const,
        databaseStatus: activeEnv === 'demo' ? ('connected' as const) : ('needs_setup' as const),
        activeEnvironment: activeEnv,
        port: currentPort,
        apiOrigin: `http://127.0.0.1:${currentPort}`,
        errorMessage: null,
        logs: [],
      },
      dataDirectories: {
        bucket: 'app' as const,
        root: 'C:\\Users\\Test\\AppData\\Local\\SmartRetail\\app',
        data: 'C:\\Users\\Test\\AppData\\Local\\SmartRetail\\app\\data',
        logs: 'C:\\Users\\Test\\AppData\\Local\\SmartRetail\\app\\logs',
        backups: 'C:\\Users\\Test\\AppData\\Local\\SmartRetail\\app\\backups',
        exports: 'C:\\Users\\Test\\AppData\\Local\\SmartRetail\\app\\exports',
      },
      preferences: {
        defaultReceiptPrinter: null,
        defaultBarcodePrinter: null,
        silentPrintEnabled: false,
      },
    })

    const switchEnvironmentMock = vi.fn(async (target: 'production' | 'demo') => {
      activeEnv = target
      loggedIn = false
      currentPort = target === 'demo' ? 59202 : 59303
      return makeRuntimeInfo().backendStatus
    })
    const reloadWindowMock = vi.fn().mockResolvedValue(false)

    window.smartretailDesktop = {
      isDesktop: true,
      getRuntimeInfo: vi.fn(async () => makeRuntimeInfo()),
      switchEnvironment: switchEnvironmentMock,
      reloadWindow: reloadWindowMock,
      onBackendStatus: () => () => {},
    }

    const demoUser = {
      id: 'demo-usr-1',
      name: 'Demo Owner',
      email: 'demo-admin@smartretail.example',
      role: 'admin' as const,
      isActive: true,
      isDemo: true,
      createdAt: '2026-12-04T00:00:00Z',
    }

    globalThis.fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input)
      if (url.endsWith('/api/system/status')) {
        expect(url).toContain(`127.0.0.1:${currentPort}`)
        return jsonResponse({
          mode: 'desktop',
          activeEnvironment: activeEnv,
          databaseDialect: 'sqlite',
          databaseStatus: activeEnv === 'demo' ? 'ready' : 'needs_setup',
          setupCompleted: activeEnv === 'demo',
          hasAdmin: activeEnv === 'demo',
          recoveryEnabled: true,
          recoverableBackups: [],
        })
      }
      if (url.endsWith('/api/auth/me')) {
        return loggedIn
          ? jsonResponse(demoUser)
          : jsonResponse({ detail: 'Not authenticated', code: 'UNAUTHORIZED' }, 401)
      }
      if (url.endsWith('/api/auth/login') && init?.method === 'POST') {
        loggedIn = true
        return jsonResponse({ user: demoUser, tokenType: 'bearer' })
      }
      if (url.endsWith('/api/categories')) return jsonResponse([])
      if (url.endsWith('/api/inventory')) {
        return jsonResponse({
          items: [],
          summary: {
            totalUnits: 0,
            costValue: 0,
            retailValue: 0,
            lowStockCount: 0,
            outOfStockCount: 0,
            healthyStockCount: 0,
          },
        })
      }
      if (url.includes('/api/inventory/movements')) return jsonResponse([])
      if (url.includes('/api/sales')) return jsonResponse({ items: [], total: 0 })
      if (url.endsWith('/api/store-settings')) {
        return jsonResponse({
          storeName: 'Janta Creation (Demo Store)',
          ownerName: 'Demo Owner',
          address: '',
          cityStatePin: '',
          phone: '',
          email: '',
          isGstRegistered: false,
          gstin: null,
          storeStateCode: '',
          invoicePrefix: 'DM',
          currencyCode: 'INR',
          currencySymbol: '₹',
          taxPricingMode: 'EXCLUSIVE',
          defaultTaxRate: 0,
          defaultPrinterFormat: '80MM',
          defaultReorderThreshold: 5,
          invoiceFooter: '',
          returnPolicy: '',
        })
      }
      if (url.includes('/api/dashboard/summary')) {
        return jsonResponse({
          totalRevenue: 0,
          grossProfit: 0,
          profitMarginPercent: 0,
          totalTransactions: 0,
          averageOrderValue: 0,
          lowStockCount: 0,
          outOfStockCount: 0,
        })
      }
      if (url.includes('/api/dashboard')) return jsonResponse([])
      return jsonResponse({ detail: 'Not found', code: 'NOT_FOUND' }, 404)
    })

    try {
      render(<App />)
      const demoBtn = await screen.findByRole('button', { name: /explore demo mode first/i })
      await user.click(demoBtn)

      expect(switchEnvironmentMock).toHaveBeenCalledWith('demo')
      expect(reloadWindowMock).toHaveBeenCalled()
      expect(await screen.findByText(/demo-admin@smartretail\.example/i)).toBeInTheDocument()

      await user.type(screen.getByLabelText(/email address/i), 'demo-admin@smartretail.example')
      await user.type(screen.getByLabelText(/password/i), 'DemoAdmin!2026')
      await user.click(screen.getByRole('button', { name: /^sign in$/i }))

      expect(await screen.findByText(/demo mode — isolated sample database/i)).toBeInTheDocument()
      await user.click(screen.getByRole('button', { name: /switch to real store/i }))
      expect(switchEnvironmentMock).toHaveBeenCalledWith('production')
    } finally {
      delete window.smartretailDesktop
    }
  })

  it('surfaces actionable error & retry controls if environment switch fails instead of hanging on Setup Step 1', async () => {
    const user = userEvent.setup()
    window.smartretailDesktop = {
      isDesktop: true,
      getRuntimeInfo: vi.fn().mockResolvedValue({
        isDesktop: true,
        appName: 'SmartRetail',
        appVersion: '0.2.1',
        isPackaged: true,
        platform: 'win32',
        arch: 'x64',
        activeEnvironment: 'production',
        apiOrigin: 'http://127.0.0.1:59401',
        backendStatus: {
          phase: 'ready',
          databaseStatus: 'needs_setup',
          activeEnvironment: 'production',
          port: 59401,
          apiOrigin: 'http://127.0.0.1:59401',
          errorMessage: null,
          logs: [],
        },
        dataDirectories: {
          bucket: 'app',
          root: 'C:\\Users\\Test\\AppData\\Local\\SmartRetail\\app',
          data: 'C:\\Users\\Test\\AppData\\Local\\SmartRetail\\app\\data',
          logs: 'C:\\Users\\Test\\AppData\\Local\\SmartRetail\\app\\logs',
          backups: 'C:\\Users\\Test\\AppData\\Local\\SmartRetail\\app\\backups',
          exports: 'C:\\Users\\Test\\AppData\\Local\\SmartRetail\\app\\exports',
        },
        preferences: {
          defaultReceiptPrinter: null,
          defaultBarcodePrinter: null,
          silentPrintEnabled: false,
        },
      }),
      switchEnvironment: vi.fn().mockResolvedValue({
        phase: 'error',
        databaseStatus: 'unreachable',
        activeEnvironment: 'demo',
        port: 59402,
        apiOrigin: 'http://127.0.0.1:59402',
        errorMessage: 'Simulated demo startup failure.',
        logs: [],
      }),
      onBackendStatus: () => () => {},
    }

    globalThis.fetch = vi.fn().mockResolvedValue(
      jsonResponse({
        mode: 'desktop',
        activeEnvironment: 'production',
        databaseDialect: 'sqlite',
        databaseStatus: 'needs_setup',
        setupCompleted: false,
        hasAdmin: false,
        recoveryEnabled: true,
        recoverableBackups: [],
      }),
    )

    try {
      render(<App />)
      await user.click(await screen.findByRole('button', { name: /explore demo mode first/i }))
      expect(await screen.findByText(/simulated demo startup failure\./i)).toBeInTheDocument()
      expect(screen.getByRole('button', { name: /restart local backend/i })).toBeInTheDocument()
    } finally {
      delete window.smartretailDesktop
    }
  })
})

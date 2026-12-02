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
      categoryId: 'cat-1',
      category: 'Travelling Bags',
      brand: 'Skybags',
      colour: 'Midnight Blue',
      size: '55 cm',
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
    if (path === '/api/categories' && method === 'GET') return jsonResponse(categories)
    if (path === '/api/users' && method === 'GET') return jsonResponse([user])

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
        categoryId: String(body.categoryId),
        category: 'Travelling Bags',
        brand: String(body.brand),
        colour: String(body.colour),
        size: String(body.size),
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
        invoiceNumber: `INV-20261202-000${sales.length + 1}`,
        createdAt: new Date().toISOString(),
        customerName: body.customerName || 'Walk-in Customer',
        paymentMethod: body.paymentMethod,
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

    return jsonResponse({ detail: 'Not found', code: 'NOT_FOUND' }, 404)
  })
}

describe('SmartRetail AI — Integrated Frontend E2E (Mocked FastAPI HTTP)', () => {
  const originalFetch = globalThis.fetch

  afterEach(() => {
    globalThis.fetch = originalFetch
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
    await user.click(screen.getByRole('link', { name: /^point of sale$/i }))
    const barcodeInput = await screen.findByLabelText(/barcode or sku lookup/i)
    await user.type(barcodeInput, '8901425001012')
    await user.click(screen.getByRole('button', { name: /add by barcode/i }))

    expect(await screen.findByText(/current bill \(1 items\)/i)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /complete checkout/i }))

    const receiptDialog = await screen.findByRole('dialog')
    expect(within(receiptDialog).getByText(/tax invoice receipt/i)).toBeInTheDocument()
    const newInvoice = within(receiptDialog).getByText(/^INV-\d{8}-\d{4}$/).textContent!
    await user.click(within(receiptDialog).getByRole('button', { name: /print receipt/i }))
    expect(printSpy).toHaveBeenCalledTimes(1)
    await user.click(within(receiptDialog).getByRole('button', { name: /^close$/i }))

    // Stock deducted from 10 -> 9
    const trolleyCard = screen.getByText('Skyline Hardside Cabin Trolley').closest('button')!
    expect(within(trolleyCard).getByText(/9 in stock/i)).toBeInTheDocument()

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
  })
})

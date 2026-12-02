import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiClientError, apiClient, setUnauthorizedHandler } from '@/services/apiClient'
import { authService } from '@/services/authService'
import { productService } from '@/services/productService'
import { storageService } from '@/services/storageService'
import { transactionService } from '@/services/transactionService'
import { formatIndianDate, formatINR } from '@/utils/formatters'

describe('Formatters & UI Preferences Storage', () => {
  it('formats Indian Rupees and dates accurately', () => {
    expect(formatINR(124500)).toBe('₹1,24,500')
    expect(formatIndianDate('2026-12-02T10:30:00.000Z')).toMatch(/Dec 2026/)
  })

  it('persists only non-sensitive store UI preferences in localStorage', () => {
    const prefs = storageService.loadStorePreferences()
    expect(prefs.storeName).toBe('Shree Ganesh Emporium & Bags')
    storageService.saveStorePreferences({ ...prefs, storeName: 'Updated Store' })
    expect(storageService.loadStorePreferences().storeName).toBe('Updated Store')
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
            categoryId: 'cat-1',
            category: 'Travelling Bags',
            brand: 'Skybags',
            colour: 'Blue',
            size: '55 cm',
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
})

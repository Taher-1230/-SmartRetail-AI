import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { SetupWizardScreen } from '@/components/desktop/SetupWizardScreen'
import { InvoicePrintModal } from '@/components/pos/InvoicePrintModal'
import { SettingsSecurityCard } from '@/components/settings/SettingsSecurityCard'
import { ToastProvider } from '@/components/shared/ToastProvider'
import { AppContext, type AppContextValue } from '@/context/appContextDef'
import { OverviewPage } from '@/pages/OverviewPage'
import { ProductsPage } from '@/pages/ProductsPage'
import { SettingsPage } from '@/pages/SettingsPage'
import { DesktopEnvironmentContext } from '@/runtime/desktopEnvironmentContext'
import { DEFAULT_STORE_SETTINGS } from '@/services/storageService'
import type { CategoryRecord, Product, Transaction } from '@/types'
import { copyTextSafely } from '@/utils/clipboard'
import { buildInvoiceDesktopPayload } from '@/utils/desktopDocumentPayload'
import { buildInvoicePdf } from '@/utils/pdfInvoice'
import { computePosPreviewTotals } from '@/utils/posCalculations'

function makeAppContext(overrides: Partial<AppContextValue> = {}): AppContextValue {
  return {
    user: {
      id: 'usr-admin',
      name: 'Owner',
      email: 'owner@smartretail.example',
      role: 'admin',
      isActive: true,
      isDemo: false,
    },
    isBootstrapping: false,
    isLoadingData: false,
    dataError: null,
    categories: [],
    products: [],
    transactions: [],
    stockAdjustments: [],
    inventorySummary: {
      totalUnits: 0,
      costValue: 0,
      retailValue: 0,
      lowStockCount: 0,
      outOfStockCount: 0,
      healthyStockCount: 0,
    },
    settings: { ...DEFAULT_STORE_SETTINGS, setupCompleted: true },
    globalSearch: '',
    setGlobalSearch: vi.fn(),
    refreshAll: vi.fn(async () => undefined),
    signIn: vi.fn(async () => ({ ok: true })),
    signOut: vi.fn(async () => undefined),
    addProduct: vi.fn(async () => ({ ok: true })),
    editProduct: vi.fn(async () => ({ ok: true })),
    removeProduct: vi.fn(async () => ({ ok: true })),
    addCategory: vi.fn(async () => ({ ok: true })),
    adjustProductStock: vi.fn(async () => ({ ok: true })),
    completeCheckout: vi.fn(async () => ({ ok: true })),
    saveStoreSettings: vi.fn(async () => ({ ok: true })),
    updateSettings: vi.fn(),
    ...overrides,
  }
}

describe('SmartRetail RC.2 Stabilization Fixes', () => {
  afterEach(() => {
    delete window.smartretailDesktop
    vi.restoreAllMocks()
  })

  it('BUG-001: uses desktop IPC clipboard and reports failures honestly without faking success', async () => {
    const copyMock = vi.fn().mockResolvedValue({ ok: true })
    window.smartretailDesktop = { isDesktop: true, copyText: copyMock }
    await expect(copyTextSafely('SR-TEST-1111-2222')).resolves.toBe(true)
    expect(copyMock).toHaveBeenCalledWith('SR-TEST-1111-2222')

    const failMock = vi.fn().mockResolvedValue({ ok: false })
    window.smartretailDesktop = { isDesktop: true, copyText: failMock }
    await expect(copyTextSafely('SR-TEST-1111-2222')).resolves.toBe(false)

    // Verify SetupWizardScreen clipboard failure fallback + error alert without mocking navigator.clipboard success
    const user = userEvent.setup()
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      new Response(
        JSON.stringify({
          recoveryCode: 'SR-FICT-1234-5678-9012',
          warning: 'Save once.',
        }),
        { status: 201, headers: { 'Content-Type': 'application/json' } },
      ),
    )

    render(
      <ToastProvider>
        <SetupWizardScreen onComplete={async () => undefined} onSwitchToDemo={async () => undefined} />
      </ToastProvider>,
    )

    await user.click(screen.getByRole('button', { name: /begin real store setup/i }))
    await user.type(screen.getByLabelText(/shop \/ business name/i), 'Janta Acceptance Fixture')
    await user.type(screen.getByLabelText(/owner \/ proprietor name/i), 'Fixture Owner')
    await user.click(screen.getByRole('button', { name: /next: billing/i }))
    await user.click(screen.getByRole('button', { name: /next: owner admin/i }))
    await user.type(screen.getByLabelText(/administrator name/i), 'Fixture Owner')
    await user.type(screen.getByLabelText(/administrator email/i), 'fixture@smartretail.example')
    await user.type(screen.getByLabelText(/password \(min 8 chars\)/i), 'StrongFixture!2026')
    await user.type(screen.getByLabelText(/confirm password/i), 'StrongFixture!2026')
    await user.click(screen.getByRole('button', { name: /complete store setup/i }))

    await screen.findByText('SR-FICT-1234-5678-9012')
    await user.click(screen.getByRole('button', { name: /copy code/i }))
    expect(await screen.findByText(/automatic clipboard copy failed/i)).toBeInTheDocument()
    expect(failMock).toHaveBeenCalledWith('SR-FICT-1234-5678-9012')
  })

  it('BUG-001: SettingsSecurityCard does not show success toast when clipboard fails', async () => {
    window.smartretailDesktop = { isDesktop: true, copyText: vi.fn().mockResolvedValue({ ok: false }) }
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      new Response(JSON.stringify({ recoveryCode: 'SR-ROT8-AAAA-BBBB', warning: 'Rotated.' }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      }),
    )
    const user = userEvent.setup()
    render(
      <ToastProvider>
        <DesktopEnvironmentContext.Provider
          value={{
            isDesktop: true,
            activeEnvironment: 'production',
            systemStatus: null,
            refreshSystemStatus: async () => null,
            switchEnvironment: async () => undefined,
            remountApplicationState: async () => undefined,
          }}
        >
          <SettingsSecurityCard userEmail="owner@smartretail.example" isAdmin />
        </DesktopEnvironmentContext.Provider>
      </ToastProvider>,
    )

    await user.type(screen.getByLabelText(/confirm current admin password/i), 'StrongFixture!2026')
    await user.click(screen.getByRole('button', { name: /generate new recovery code/i }))
    await screen.findByText('SR-ROT8-AAAA-BBBB')
    await user.click(screen.getByRole('button', { name: /copy new recovery code/i }))
    expect(await screen.findByText(/automatic copy failed/i)).toBeInTheDocument()
    expect(screen.queryByText('Recovery code copied')).not.toBeInTheDocument()
  })

  it('BUG-002: guides owner from empty Products page to Category setup and back to Products', async () => {
    const user = userEvent.setup()
    const createdCategories: CategoryRecord[] = []
    const appCtx = makeAppContext({
      categories: createdCategories,
      addCategory: vi.fn(async (name: string, description?: string) => {
        const rec: CategoryRecord = {
          id: 'cat-new',
          name,
          description: description ?? null,
          createdAt: '2026-12-05T00:00:00Z',
        }
        createdCategories.push(rec)
        return { ok: true, data: rec }
      }),
    })

    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      new Response(JSON.stringify([]), { status: 200, headers: { 'Content-Type': 'application/json' } }),
    )

    render(
      <ToastProvider>
        <AppContext.Provider value={appCtx}>
          <MemoryRouter initialEntries={['/products']}>
            <Routes>
              <Route path="/products" element={<ProductsPage />} />
              <Route path="/settings" element={<SettingsPage />} />
            </Routes>
          </MemoryRouter>
        </AppContext.Provider>
      </ToastProvider>,
    )

    expect(screen.getByRole('button', { name: /add product/i })).toBeDisabled()
    expect(screen.getByText(/create a category before adding products/i)).toBeInTheDocument()
    await user.click(screen.getAllByRole('button', { name: /create category/i })[0])

    expect(await screen.findByText(/store settings & administration/i)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /return to products/i })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /return to products/i }))
    expect(await screen.findByText(/product catalog & barcodes/i)).toBeInTheDocument()
  })

  it('BUG-003 & BUG-007: displays SQLite environment labels, fixed Recharts tooltip, and Avg gross bill clarity', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = String(input)
      if (url.includes('/api/dashboard/summary')) {
        return new Response(
          JSON.stringify({
            totalRevenue: 37500,
            taxCollected: 0,
            grossProfit: 23500,
            profitMarginPercent: 62.7,
            totalTransactions: 4,
            averageOrderValue: 10125,
            lowStockCount: 0,
            outOfStockCount: 0,
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        )
      }
      if (url.includes('/api/dashboard/revenue')) {
        return new Response(
          JSON.stringify([{ dateKey: '2026-12-05', label: '05 Dec', revenue: 37500, profit: 23500, transactions: 4 }]),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        )
      }
      if (url.includes('/api/backups')) {
        return new Response(
          JSON.stringify({ items: [], autoBackupEnabled: true, backupRetentionCount: 14, customBackupDir: null }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        )
      }
      return new Response(JSON.stringify([]), { status: 200, headers: { 'Content-Type': 'application/json' } })
    })

    window.smartretailDesktop = {
      isDesktop: true,
      getRuntimeInfo: vi.fn().mockResolvedValue({
        activeEnvironment: 'production',
        dataDirectories: { bucket: 'app', root: 'C:\\app', data: 'C:\\data', backups: 'C:\\backups', logs: 'C:\\logs' },
        backendStatus: { phase: 'ready', databaseStatus: 'ready', port: 59000, apiOrigin: 'http://127.0.0.1:59000', logs: [] },
        preferences: { defaultReceiptPrinter: null, defaultBarcodePrinter: null, silentPrintEnabled: false },
      }),
      listPrinters: vi.fn().mockResolvedValue([]),
    }

    const appCtx = makeAppContext({
      categories: [{ id: 'cat-1', name: 'Bags', description: null, createdAt: '2026-12-05T00:00:00Z' }],
    })

    render(
      <ToastProvider>
        <DesktopEnvironmentContext.Provider
          value={{
            isDesktop: true,
            activeEnvironment: 'production',
            systemStatus: null,
            refreshSystemStatus: async () => null,
            switchEnvironment: async () => undefined,
            remountApplicationState: async () => undefined,
          }}
        >
          <AppContext.Provider value={appCtx}>
            <MemoryRouter initialEntries={['/']}>
              <OverviewPage />
              <SettingsPage />
            </MemoryRouter>
          </AppContext.Provider>
        </DesktopEnvironmentContext.Provider>
      </ToastProvider>,
    )

    expect(await screen.findByText(/live analytics computed from local sqlite \(real store\)/i)).toBeInTheDocument()
    expect(screen.getByText(/avg gross bill \(excl\. tax\)/i)).toBeInTheDocument()
    expect(screen.getByText('Real Store SQLite')).toBeInTheDocument()
    expect(screen.getByText(/local real store sqlite categories/i)).toBeInTheDocument()
    expect(document.body.innerHTML).not.toMatch(/PostgreSQL/i)
  })

  it('BUG-004: normalizes Decimal-string API invoice payloads across IPC saveDocumentPdf and printDocument', async () => {
    const savePdfMock = vi.fn().mockResolvedValue({ status: 'saved', filePath: 'C:\\Temp\\JC-1.pdf', message: 'Saved.' })
    const printMock = vi.fn().mockResolvedValue({ status: 'submitted', message: 'Printed.' })
    window.smartretailDesktop = {
      isDesktop: true,
      getRuntimeInfo: vi.fn().mockResolvedValue({
        activeEnvironment: 'production',
        preferences: { defaultReceiptPrinter: null, defaultBarcodePrinter: null, silentPrintEnabled: false },
      }),
      saveDocumentPdf: savePdfMock,
      printDocument: printMock,
    }

    const decimalApiTxn = {
      id: 'sale-1',
      invoiceNumber: 'JC-20261205-0009',
      createdAt: '2026-12-05T10:00:00Z',
      customerName: 'Asha Mehta',
      customerPhone: '9825000001',
      paymentMethod: 'Cash',
      billType: 'TAX_INVOICE',
      discountMode: 'AMOUNT',
      extraDiscountInput: 0,
      subtotal: '2380.95',
      discountTotal: '0.00',
      taxAmount: '119.05',
      cgstAmount: '59.53',
      sgstAmount: '59.52',
      igstAmount: '0.00',
      totalAmount: '2500.00',
      grossProfit: '500.00',
      cashierName: 'Owner',
      settlement: { status: 'PARTIAL', received: '1500.00', outstanding: '1000.00', receivableReduction: '0.00', dueDate: '2026-12-12' },
      advanceApplied: '500.00',
      initialPayments: [{ method: 'Cash', amount: '1000.00' }],
      items: [
        {
          id: 'item-1',
          productId: 'prod-1',
          productName: 'Premium Trolley Bag',
          sku: 'D7-CABIN',
          category: 'Bags',
          hsnCode: '42021220',
          quantity: 2,
          unitPrice: '1190.48',
          unitCost: 800,
          discountAmount: '0.00',
          taxRate: '5.00',
          taxAmount: '119.05',
          lineTotal: '2500.00',
        },
      ],
    } as unknown as Transaction

    const normalized = buildInvoiceDesktopPayload(decimalApiTxn, DEFAULT_STORE_SETTINGS, 'A4')
    expect(normalized.items[0].taxRate).toBe(5)
    expect(typeof normalized.items[0].taxRate).toBe('number')
    expect(normalized.subtotal).toBe(2380.95)
    expect(normalized.totalAmount).toBe(2500)
    expect(normalized.balanceDue).toBe(1000)

    const user = userEvent.setup()
    render(
      <ToastProvider>
        <InvoicePrintModal
          open
          onOpenChange={vi.fn()}
          transaction={decimalApiTxn}
          settings={{ ...DEFAULT_STORE_SETTINGS, isGstRegistered: true, gstin: '24AAAAA0000A1Z5' }}
        />
      </ToastProvider>,
    )

    await user.click(screen.getByRole('button', { name: /download pdf/i }))
    await waitFor(() => expect(savePdfMock).toHaveBeenCalledTimes(1))
    expect(savePdfMock.mock.calls[0][0].items[0].taxRate).toBe(5)

    await user.click(screen.getByRole('button', { name: /print \(/i }))
    await waitFor(() => expect(printMock).toHaveBeenCalledTimes(1))

    for (const fmt of ['A4', '80MM', '58MM'] as const) {
      const pdfBytes = buildInvoicePdf(decimalApiTxn, DEFAULT_STORE_SETTINGS, fmt).output('arraybuffer')
      expect(new TextDecoder().decode(pdfBytes.slice(0, 5))).toBe('%PDF-')
    }

    expect(() =>
      buildInvoiceDesktopPayload(
        { ...decimalApiTxn, items: [{ ...decimalApiTxn.items[0], taxRate: 'bad-rate' as never }] },
        DEFAULT_STORE_SETTINGS,
        'A4',
      ),
    ).toThrow(/items\[0\]\.taxRate/i)
  })

  it('ISSUE-006: computes exact totals for quantities 1 through 5 on a Rs. 1,500 item', () => {
    const product: Product = {
      id: 'prod-1500',
      name: 'Premium Trolley Bag',
      sku: 'TB-1500',
      barcode: '8901234560012',
      barcodeSource: 'INTERNAL',
      categoryId: 'cat-1',
      category: 'Travelling Bags',
      brand: 'Janta',
      colour: 'Black',
      size: 'Medium',
      taxRate: 0,
      purchasePrice: 1000,
      sellingPrice: 1500,
      stockQuantity: 20,
      reorderThreshold: 5,
      isActive: true,
      createdAt: '2026-12-05T00:00:00Z',
      updatedAt: '2026-12-05T00:00:00Z',
    }
    const settings = { ...DEFAULT_STORE_SETTINGS, isGstRegistered: false }

    for (const qty of [1, 2, 3, 4, 5]) {
      const result = computePosPreviewTotals(
        [{ product, quantity: qty, discountPercent: 0 }],
        settings,
        'AMOUNT',
        '0',
        'INTRA_STATE',
      )
      expect(result.subtotal).toBe(qty * 1500)
      expect(result.grandTotal).toBe(qty * 1500)
    }
  })
})

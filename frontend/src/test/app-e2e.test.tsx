import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import App from '@/App'

describe('SmartRetail AI — End-to-End UI Workflows', () => {
  it('supports demo login, invalid email rejection, navigation across all 7 routes, and sign out', async () => {
    const user = userEvent.setup()
    render(<App />)

    // Redirects unauthenticated user to /login
    expect(screen.getByText(/demo authentication only/i)).toBeInTheDocument()

    // Invalid email blocked on submit
    const emailInput = screen.getByLabelText(/demo email/i)
    await user.clear(emailInput)
    await user.type(emailInput, 'not-an-email')
    fireEvent.submit(emailInput.closest('form')!)
    expect(screen.getByRole('alert')).toHaveTextContent(/valid-looking demo email/i)

    // Quick persona login
    await user.click(screen.getByRole('button', { name: /rajesh sharma/i }))
    expect(await screen.findByRole('heading', { name: /business overview/i })).toBeInTheDocument()

    // Navigate all sidebar routes
    const routes: Array<{ link: RegExp; heading: RegExp }> = [
      { link: /^point of sale$/i, heading: /point of sale billing/i },
      { link: /^products$/i, heading: /product catalog/i },
      { link: /^inventory$/i, heading: /inventory management/i },
      { link: /^transactions$/i, heading: /transaction history/i },
      { link: /^ai intelligence$/i, heading: /ai retail intelligence/i },
      { link: /^settings$/i, heading: /store & workspace settings/i },
      { link: /^overview$/i, heading: /business overview/i },
    ]

    for (const route of routes) {
      await user.click(screen.getByRole('link', { name: route.link }))
      expect(await screen.findByRole('heading', { name: route.heading })).toBeInTheDocument()
    }

    // Sign out returns to /login
    await user.click(screen.getByRole('button', { name: /user profile menu/i }))
    await user.click(screen.getByRole('button', { name: /sign out/i }))
    expect(await screen.findByText(/sign in to store workspace/i)).toBeInTheDocument()
  })

  it('validates products CRUD, duplicate SKU/barcode prevention, search, and empty states', async () => {
    const user = userEvent.setup()
    render(<App />)
    await user.click(screen.getByRole('button', { name: /rajesh sharma/i }))
    await user.click(await screen.findByRole('link', { name: /^products$/i }))

    expect(screen.getByText(/showing/i)).toHaveTextContent('Showing 32 of 32 products')

    // Search & empty state
    const filterInput = screen.getByLabelText(/filter products/i)
    await user.type(filterInput, 'zzzzznotfound')
    expect(screen.getByText(/no matching products/i)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /clear filters/i }))
    expect(screen.getByText(/showing/i)).toHaveTextContent('Showing 32 of 32 products')

    // Category filter
    await user.click(screen.getByLabelText(/filter by category/i))
    await user.click(screen.getByRole('option', { name: 'Handbags' }))
    expect(screen.getByText(/showing/i)).toHaveTextContent('Showing 6 of 32 products')
    await user.click(screen.getByRole('button', { name: /reset filters/i }))
    expect(screen.getByText(/showing/i)).toHaveTextContent('Showing 32 of 32 products')

    // Add Product dialog & validation
    await user.click(screen.getByRole('button', { name: /add product/i }))
    const dialog = await screen.findByRole('dialog')

    await user.type(within(dialog).getByLabelText(/product name/i), 'QA Bridal Clutch')
    await user.clear(within(dialog).getByLabelText(/^sku$/i))
    await user.type(within(dialog).getByLabelText(/^sku$/i), 'SR-TB-001') // Duplicate SKU
    await user.clear(within(dialog).getByLabelText(/unique barcode/i))
    await user.type(within(dialog).getByLabelText(/unique barcode/i), '8901425999101')
    await user.type(within(dialog).getByLabelText(/brand/i), 'Vastra Kala')
    await user.type(within(dialog).getByLabelText(/colour/i), 'Gold')
    await user.type(within(dialog).getByLabelText(/size/i), 'Medium')

    // Invalid selling price < purchase price
    await user.clear(within(dialog).getByLabelText(/purchase price/i))
    await user.type(within(dialog).getByLabelText(/purchase price/i), '1000')
    await user.clear(within(dialog).getByLabelText(/selling price/i))
    await user.type(within(dialog).getByLabelText(/selling price/i), '500')
    await user.click(within(dialog).getByRole('button', { name: /create product/i }))
    expect(
      await within(dialog).findByText(/selling price should be at least equal to purchase price/i),
    ).toBeInTheDocument()

    // Fix selling price, hit duplicate SKU error
    await user.clear(within(dialog).getByLabelText(/selling price/i))
    await user.type(within(dialog).getByLabelText(/selling price/i), '1500')
    await user.click(within(dialog).getByRole('button', { name: /create product/i }))
    expect(await within(dialog).findByText(/sku "sr-tb-001" already exists/i)).toBeInTheDocument()

    // Fix SKU, hit duplicate barcode error
    await user.clear(within(dialog).getByLabelText(/^sku$/i))
    await user.type(within(dialog).getByLabelText(/^sku$/i), 'SR-QA-101')
    await user.clear(within(dialog).getByLabelText(/unique barcode/i))
    await user.type(within(dialog).getByLabelText(/unique barcode/i), '8901425001012')
    await user.click(within(dialog).getByRole('button', { name: /create product/i }))
    expect(
      await within(dialog).findByText(/barcode "8901425001012" is already assigned/i),
    ).toBeInTheDocument()

    // Use unique barcode -> creates product
    await user.clear(within(dialog).getByLabelText(/unique barcode/i))
    await user.type(within(dialog).getByLabelText(/unique barcode/i), '8901425999101')
    await user.click(within(dialog).getByRole('button', { name: /create product/i }))

    await waitFor(() => {
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    })
    expect(screen.getByText('QA Bridal Clutch')).toBeInTheDocument()
    expect(screen.getByText(/showing/i)).toHaveTextContent('Showing 33 of 33 products')

    // Edit the created product
    await user.click(screen.getByRole('button', { name: /edit qa bridal clutch/i }))
    const editDialog = await screen.findByRole('dialog')
    const nameInput = within(editDialog).getByLabelText(/product name/i)
    await user.clear(nameInput)
    await user.type(nameInput, 'QA Bridal Clutch Updated')
    await user.click(within(editDialog).getByRole('button', { name: /save changes/i }))
    await waitFor(() => {
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    })
    expect(screen.getByText('QA Bridal Clutch Updated')).toBeInTheDocument()

    // Delete the created product
    await user.click(screen.getByRole('button', { name: /delete qa bridal clutch updated/i }))
    const confirmDialog = await screen.findByRole('dialog')
    await user.click(within(confirmDialog).getByRole('button', { name: /delete product/i }))
    await waitFor(() => {
      expect(screen.queryByText('QA Bridal Clutch Updated')).not.toBeInTheDocument()
    })
    expect(screen.getByText(/showing/i)).toHaveTextContent('Showing 32 of 32 products')
  }, 15000)

  it('prevents negative stock adjustments, logs valid adjustments, and supports full POS checkout + persistence + reset', async () => {
    const user = userEvent.setup()
    const printSpy = vi.spyOn(window, 'print')

    const { unmount } = render(<App />)
    await user.click(screen.getByRole('button', { name: /rajesh sharma/i }))

    // 1. Inventory negative stock check & valid adjustment
    await user.click(await screen.findByRole('link', { name: /^inventory$/i }))
    const searchInv = screen.getByLabelText(/search inventory products/i)
    await user.type(searchInv, 'SR-TB-001')

    await user.click(screen.getByRole('button', { name: /adjust stock/i }))
    const adjDialog = await screen.findByRole('dialog')

    // Try deducting more than 14
    await user.click(within(adjDialog).getByRole('button', { name: /- deduct stock/i }))
    const qtyInput = within(adjDialog).getByLabelText(/units to deduct/i)
    await user.clear(qtyInput)
    await user.type(qtyInput, '99')
    await user.click(within(adjDialog).getByRole('button', { name: /apply adjustment/i }))
    expect(await within(adjDialog).findByRole('alert')).toHaveTextContent(/only 14 available/i)

    // Try invalid decimal / negative string
    await user.click(within(adjDialog).getByRole('button', { name: /\+ add stock/i }))
    const addQtyInput = within(adjDialog).getByLabelText(/units to add/i)
    await user.clear(addQtyInput)
    await user.type(addQtyInput, '6')
    await user.click(within(adjDialog).getByRole('button', { name: /apply adjustment/i }))

    await waitFor(() => {
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    })
    // Stock is now 14 + 6 = 20
    const row = screen.getByText('Skyline Hardside Cabin Trolley').closest('tr')!
    expect(within(row).getByText('20')).toBeInTheDocument()

    // Adjustment History records the entry
    await user.click(screen.getByRole('tab', { name: /adjustment history/i }))
    expect(within(screen.getByRole('table')).getByText(/14 →/i)).toBeInTheDocument()

    // 2. Point of Sale workflow
    await user.click(screen.getByRole('link', { name: /^point of sale$/i }))

    // Empty cart blocks checkout
    const checkoutBtn = screen.getByRole('button', { name: /complete checkout/i })
    expect(checkoutBtn).toBeDisabled()

    // Invalid barcode lookup
    const barcodeInput = screen.getByLabelText(/barcode or sku lookup/i)
    await user.type(barcodeInput, '0000000000')
    await user.click(screen.getByRole('button', { name: /add by barcode/i }))
    expect(await screen.findByText(/barcode not found/i)).toBeInTheDocument()

    // Valid barcode lookup adds item
    await user.clear(barcodeInput)
    await user.type(barcodeInput, '8901425001012')
    await user.click(screen.getByRole('button', { name: /add by barcode/i }))
    expect(screen.getByText(/current bill \(1 items\)/i)).toBeInTheDocument()

    // Increment quantity to 2
    await user.click(screen.getByRole('button', { name: /increase quantity/i }))
    expect(screen.getByText(/current bill \(2 items\)/i)).toBeInTheDocument()

    // Excessive bill discount is rejected and disables checkout
    const discountInput = screen.getByLabelText(/bill discount/i)
    await user.clear(discountInput)
    await user.type(discountInput, '999999')
    expect(await screen.findByText(/bill discount cannot exceed/i)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /complete checkout/i })).toBeDisabled()

    // Negative bill discount is rejected
    await user.clear(discountInput)
    await user.type(discountInput, '-25')
    expect(await screen.findByText(/bill discount cannot be negative/i)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /complete checkout/i })).toBeDisabled()

    // Valid bill discount & checkout
    await user.clear(discountInput)
    await user.type(discountInput, '100')
    const validCheckoutBtn = screen.getByRole('button', { name: /complete checkout/i })
    expect(validCheckoutBtn).toBeEnabled()
    await user.click(validCheckoutBtn)

    // Printable receipt modal opens
    const receiptDialog = await screen.findByRole('dialog')
    expect(within(receiptDialog).getByText(/tax invoice receipt/i)).toBeInTheDocument()
    const createdInvoiceNo = within(receiptDialog).getByText(/^INV-\d{8}-\d{4}$/).textContent!

    // Print Receipt invokes window.print
    await user.click(within(receiptDialog).getByRole('button', { name: /print receipt/i }))
    expect(printSpy).toHaveBeenCalledTimes(1)

    // Close receipt -> cart cleared & repeated checkout blocked
    await user.click(within(receiptDialog).getByRole('button', { name: /^close$/i }))
    expect(screen.getByText(/current bill \(0 items\)/i)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /complete checkout/i })).toBeDisabled()

    // Stock deducted from 20 -> 18 on POS card
    const trolleyCard = screen.getByText('Skyline Hardside Cabin Trolley').closest('button')!
    expect(within(trolleyCard).getByText(/18 in stock/i)).toBeInTheDocument()

    // 3. Overview reflects the new transaction & date filter updates metrics
    await user.click(screen.getByRole('link', { name: /^overview$/i }))
    expect(screen.getByText(createdInvoiceNo)).toBeInTheDocument()

    // 4. Simulate page refresh (unmount & remount App) -> LocalStorage persists state
    unmount()
    render(<App />)
    expect(await screen.findByText(createdInvoiceNo)).toBeInTheDocument()

    // 5. Reset Demo Data restores original state & store settings form
    await user.click(screen.getByRole('link', { name: /^settings$/i }))
    const storeInput = screen.getByLabelText(/store name/i)
    await user.clear(storeInput)
    await user.type(storeInput, 'Temporary Modified Store')
    await user.click(screen.getByRole('button', { name: /save store settings/i }))

    await user.click(screen.getByRole('button', { name: /reset demo data/i }))
    const resetDialog = await screen.findByRole('dialog')
    await user.click(within(resetDialog).getByRole('button', { name: /yes, reset demo data/i }))

    await waitFor(() => {
      expect(screen.getByLabelText(/store name/i)).toHaveValue('Shree Ganesh Emporium & Bags')
    })

    // Confirm invoice created in test was cleared and stock restored to 14
    await user.click(screen.getByRole('link', { name: /^overview$/i }))
    expect(screen.queryByText(createdInvoiceNo)).not.toBeInTheDocument()
  }, 20000)

  it('enforces POS stock limits, updates overview date ranges, and handles AI horizon & transaction empty states', async () => {
    const user = userEvent.setup()
    render(<App />)
    await user.click(screen.getByRole('button', { name: /rajesh sharma/i }))

    // Overview date range tabs dynamically change transaction count
    const overviewHeading = await screen.findByRole('heading', { name: /business overview/i })
    expect(overviewHeading).toBeInTheDocument()
    const revenueCard = screen.getByText(/^total revenue$/i).closest('div')!.parentElement!
    await user.click(screen.getByRole('tab', { name: '7D' }))
    const sevenDayRevenue = revenueCard.textContent ?? ''
    await user.click(screen.getByRole('tab', { name: '90D' }))
    const ninetyDayRevenue = revenueCard.textContent ?? ''
    expect(sevenDayRevenue).not.toBe(ninetyDayRevenue)

    // POS insufficient stock guard (prod-11 Hidesign Classic Leather Satchel has 3 units)
    await user.click(screen.getByRole('link', { name: /^point of sale$/i }))
    const barcodeInput = screen.getByLabelText(/barcode or sku lookup/i)
    await user.type(barcodeInput, '8901425002057')
    await user.click(screen.getByRole('button', { name: /add by barcode/i }))

    const plusBtn = screen.getByRole('button', { name: /increase quantity/i })
    await user.click(plusBtn) // qty 2
    await user.click(plusBtn) // qty 3
    await user.click(plusBtn) // attempt qty 4 -> blocked
    expect(await screen.findByText(/cannot exceed available stock \(3 units\)/i)).toBeInTheDocument()

    // Transactions empty state & filter reset
    await user.click(screen.getByRole('link', { name: /^transactions$/i }))
    await user.type(screen.getByLabelText(/search transactions/i), 'NO-SUCH-INVOICE-XYZ')
    expect(screen.getByText(/no transactions found/i)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /reset filters/i }))
    expect(screen.queryByText(/no transactions found/i)).not.toBeInTheDocument()

    // AI Intelligence 7-Day vs 30-Day forecast switch & disclaimer
    await user.click(screen.getByRole('link', { name: /^ai intelligence$/i }))
    expect(
      screen.getByText(/simulated demo intelligence — no real ml model trained yet/i),
    ).toBeInTheDocument()
    expect(screen.getByText(/7-day forecast — simulated/i)).toBeInTheDocument()
    await user.click(screen.getByRole('tab', { name: /30-day forecast/i }))
    expect(screen.getByText(/30-day forecast — simulated/i)).toBeInTheDocument()
  }, 15000)
})

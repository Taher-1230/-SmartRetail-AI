import { useEffect, useRef, useState, type FormEvent } from 'react'
import { CustomerPicker } from '@/components/business/CustomerPicker'
import { RecordPaymentDialog } from '@/components/business/RecordPaymentDialog'
import { InvoicePrintModal } from '@/components/pos/InvoicePrintModal'
import { PageHeader } from '@/components/shared/PageHeader'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Input, Label } from '@/components/ui/input'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { useApp } from '@/hooks/useApp'
import { tenderNames, type Customer } from '@/services/businessService'
import { orderService, type Order, type OrderCreate } from '@/services/orderService'
import type { Transaction } from '@/types'
import { downloadBusinessPdf } from '@/utils/businessExports'
import { businessToday, formatIndianDate, formatINR } from '@/utils/formatters'

const statusNames = { DRAFT: 'Quotation', CONFIRMED: 'Confirmed', READY: 'Ready', COMPLETED: 'Completed', CANCELLED: 'Cancelled' }
const money = (value: string) => formatINR(Number(value), true)
type OrderLine = OrderCreate['items'][number]

export function OrdersPage() {
  const { user, products, settings, refreshAll } = useApp()
  const isAdmin = user?.role === 'admin'
  const [orders, setOrders] = useState<Order[]>([])
  const [query, setQuery] = useState('')
  const [status, setStatus] = useState('')
  const [revision, setRevision] = useState(0)
  const [selected, setSelected] = useState<Order | null>(null)
  const [creating, setCreating] = useState(false)
  const [customer, setCustomer] = useState<Customer | null>(null)
  const [picking, setPicking] = useState(false)
  const [lines, setLines] = useState<OrderLine[]>([])
  const [action, setAction] = useState<'confirm' | 'ready' | 'cancel' | 'invoice' | null>(null)
  const [advance, setAdvance] = useState(false)
  const [sale, setSale] = useState<Transaction | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const pending = useRef<{ body: string; key: string } | null>(null)

  useEffect(() => {
    const request = new AbortController()
    const timer = window.setTimeout(() => {
      void orderService.list(query, status, request.signal).then(
        (rows) => { if (!request.signal.aborted) setOrders(rows) },
        (cause: unknown) => { if (!request.signal.aborted) setError(cause instanceof Error ? cause.message : 'Unable to load orders.') },
      )
    }, 120)
    return () => { request.abort(); window.clearTimeout(timer) }
  }, [query, status, revision])

  function requestKey(operation: string, input: unknown) {
    const body = JSON.stringify({ operation, input })
    if (pending.current?.body === body) return pending.current.key
    const key = crypto.randomUUID()
    pending.current = { body, key }
    return key
  }

  async function selectOrder(id: string) {
    setError('')
    setAction(null)
    setBusy(true)
    try {
      setSelected(await orderService.get(id))
      setCreating(false)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to open the order.')
    } finally {
      setBusy(false)
    }
  }

  async function saveQuote(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!customer || lines.length === 0 || lines.some((line) => !line.productId)) {
      setError('Select a customer and add at least one catalogue item.')
      return
    }
    const form = new FormData(event.currentTarget)
    const value = (name: string) => String(form.get(name) ?? '').trim()
    const payload: OrderCreate = {
      customerId: customer.id, validThrough: value('validDate'), deliveryDate: value('deliveryDate') || undefined,
      eventDate: value('eventDate') || undefined, notes: value('notes'), items: lines,
      extraDiscountAmount: value('discount') || undefined, taxSupplyType: value('supply') === 'INTER_STATE' ? 'INTER_STATE' : 'INTRA_STATE',
      pricingApprovalReason: value('approval') || undefined,
    }
    setError('')
    setBusy(true)
    try {
      setSelected(await orderService.create(payload, requestKey('quote', payload)))
      setCreating(false)
      setRevision((count) => count + 1)
      pending.current = null
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to save the quotation.')
    } finally {
      setBusy(false)
    }
  }

  async function applyAction(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!selected || !action) return
    const form = new FormData(event.currentTarget)
    const value = (name: string) => String(form.get(name) ?? '').trim()
    const amount = value('amount')
    const body = action === 'invoice' ? {
      payments: amount && Number(amount) > 0 ? [{ method: value('method'), amount }] : [],
      paymentDueDate: value('dueDate') || undefined, creditOverrideReason: value('creditReason') || undefined,
      pricingApprovalReason: value('priceReason') || undefined,
    } : action === 'cancel' ? { reason: value('reason'), refundMethod: value('method') || undefined } : {}
    const key = requestKey(action + selected.id, body)
    setError('')
    setBusy(true)
    try {
      if (action === 'invoice') {
        setSale(await orderService.invoice(selected.id, body, key))
        setSelected(await orderService.get(selected.id))
      } else {
        setSelected(await orderService.transition(selected.id, action, body, key))
      }
      setAction(null)
      setRevision((count) => count + 1)
      pending.current = null
      await refreshAll()
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to update the order.')
    } finally {
      setBusy(false)
    }
  }

  function exportQuote(order: Order) {
    void downloadBusinessPdf(order.quotationReference + '.pdf', 'Quotation ' + order.quotationReference, [
      settings.storeName, order.customer.name + ' · ' + order.customer.phone, order.customer.address,
      'Valid through ' + order.validThrough + (order.deliveryDate ? ' · Delivery ' + order.deliveryDate : ''),
      'Total INR ' + order.totalAmount + ' · GST INR ' + order.taxAmount, order.notes,
    ], ['Item', 'Qty', 'Price', 'Discount', 'Tax', 'Total'], order.items.map((row) => [
      row.productName, row.quantity, row.unitPrice, row.discount, row.taxAmount, row.lineTotal,
    ])).catch(() => setError('Unable to prepare the quotation PDF.'))
  }

  return (
    <div className="space-y-4">
      <PageHeader title="Quotations and Wedding Orders" description="Prepare quotations, reserve stock and convert orders to invoices."
        actions={<Button onClick={() => { setCreating(true); setSelected(null); setAction(null); setCustomer(null); setLines([]); setError('') }}>New quotation</Button>} />
      {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
      {creating && <Card className="space-y-3 p-4">
        <div className="flex flex-wrap items-center gap-3">
          <h2 className="font-semibold">New quotation</h2><Button variant="outline" size="sm" onClick={() => setPicking(true)}>{customer?.name ?? 'Select customer'}</Button>
        </div>
        <form onSubmit={(event) => void saveQuote(event)} className="space-y-3">
          <div className="grid gap-3 sm:grid-cols-3">
            <Label className="block">Valid through<Input type="date" name="validDate" required min={businessToday()} defaultValue={businessToday()} /></Label>
            <Label className="block">Expected delivery<Input type="date" name="deliveryDate" min={businessToday()} /></Label>
            <Label className="block">Wedding or event date<Input type="date" name="eventDate" min={businessToday()} /></Label>
            <Label className="block">Bill discount (₹)<Input type="number" name="discount" min="0" step="0.01" /></Label>
            {settings.isGstRegistered && <Label className="block">GST supply<select className="mt-1 block rounded border p-2" name="supply"><option value="INTRA_STATE">Intra-state</option><option value="INTER_STATE">Inter-state</option></select></Label>}
            <Label className="block">Notes<Input name="notes" maxLength={500} /></Label>
            {isAdmin && <Label className="block">Price approval reason<Input name="approval" minLength={3} maxLength={500} /></Label>}
          </div>
          {lines.map((line, index) => <div className="flex flex-wrap items-end gap-3 border-t pt-3" key={index}>
            <Label className="block">Product<select className="mt-1 block max-w-xs rounded border p-2" required value={line.productId} onChange={(event) => setLines(lines.map((row, i) => i === index ? { ...row, productId: event.target.value } : row))}>
              <option value="">Choose product</option>
              {products.filter((row) => row.isActive).map((row) => <option key={row.id} value={row.id}>{row.name} · {row.stockQuantity} physical / {row.availableToSell ?? row.stockQuantity} available</option>)}
            </select></Label>
            <Label className="block w-24">Quantity<Input type="number" required min="1" value={line.quantity || ''} onChange={(event) => setLines(lines.map((row, i) => i === index ? { ...row, quantity: Number(event.target.value) } : row))} /></Label>
            {isAdmin && <Label className="block">Agreed unit price (₹)<Input type="number" min="0.01" step="0.01" value={line.unitPriceOverride ?? ''} onChange={(event) => setLines(lines.map((row, i) => i === index ? { ...row, unitPriceOverride: event.target.value || undefined } : row))} /></Label>}
            <Button type="button" variant="ghost" onClick={() => setLines(lines.filter((_row, i) => i !== index))}>Remove</Button>
          </div>)}
          <div className="flex flex-wrap gap-2">
            <Button type="button" variant="outline" onClick={() => setLines([...lines, { productId: '', quantity: 1 }])}>Add product</Button>
            <Button type="submit" disabled={busy}>Save quotation</Button>
            <Button type="button" variant="ghost" onClick={() => setCreating(false)}>Cancel</Button>
          </div>
        </form>
      </Card>}
      {selected && <Card className="space-y-3 overflow-x-auto p-4">
        <div className="flex flex-wrap items-center gap-3">
          <h2 className="font-semibold">{selected.orderReference ?? selected.quotationReference} · {selected.customer.name}</h2>
          <Button variant="outline" size="sm" onClick={() => exportQuote(selected)}>Quotation PDF</Button>
        </div>
        <p className="text-sm">{statusNames[selected.status]} · Total {money(selected.totalAmount)} · Unapplied advance {money(selected.advanceBalance)} · Remaining {money(selected.remainingAmount)}</p>
        <p className="text-sm">Valid through {formatIndianDate(selected.validThrough)}{selected.deliveryDate && ' · Delivery ' + formatIndianDate(selected.deliveryDate)}</p>
        <Table>
          <TableHeader><TableRow><TableHead>Product</TableHead><TableHead>Quantity</TableHead><TableHead>Agreed price</TableHead><TableHead>Physical stock</TableHead><TableHead>Available to sell</TableHead><TableHead>Total</TableHead></TableRow></TableHeader>
          <TableBody>{selected.items.map((row) => <TableRow key={row.productId}><TableCell>{row.productName}</TableCell><TableCell>{row.quantity}</TableCell><TableCell>{money(row.unitPrice)}</TableCell><TableCell>{row.physicalStock}</TableCell><TableCell>{row.availableToSell}</TableCell><TableCell>{money(row.lineTotal)}</TableCell></TableRow>)}</TableBody>
        </Table>
        {isAdmin && <div className="flex flex-wrap gap-2">
          {selected.status === 'DRAFT' && <Button size="sm" onClick={() => setAction('confirm')}>Confirm and reserve</Button>}
          {selected.status === 'CONFIRMED' && <Button size="sm" variant="outline" onClick={() => setAction('ready')}>Mark ready</Button>}
          {(selected.status === 'CONFIRMED' || selected.status === 'READY') && <>
            <Button size="sm" variant="outline" disabled={Number(selected.remainingAmount) <= 0} onClick={() => setAdvance(true)}>Record advance</Button>
            <Button size="sm" onClick={() => setAction('invoice')}>Create final invoice</Button>
          </>}
          {selected.status !== 'COMPLETED' && selected.status !== 'CANCELLED' &&
            <Button size="sm" variant="outline" onClick={() => setAction('cancel')}>Cancel order</Button>}
        </div>}
        {action && <form className="flex flex-wrap items-end gap-3 rounded border p-3" onSubmit={(event) => void applyAction(event)}>
          {action === 'cancel' && <Label className="block">Cancellation reason<Input name="reason" minLength={3} maxLength={500} required /></Label>}
          {(action === 'invoice' || (action === 'cancel' && Number(selected.advanceBalance) > 0)) && <Label className="block">
            {action === 'invoice' ? 'Recorded payment method' : 'Recorded refund method'}
            <select className="mt-1 block rounded border p-2" name="method">{Object.entries(tenderNames).map(([method, label]) => <option key={method} value={method}>{label}</option>)}</select>
          </Label>}
          {action === 'invoice' && <>
            <Label className="block">Amount received (₹)<Input key={selected.id} name="amount" type="number" min="0" step="0.01" max={selected.remainingAmount} defaultValue={selected.remainingAmount} /></Label>
            <Label className="block">Udhaar due date<Input name="dueDate" type="date" min={businessToday()} /></Label>
            <Label className="block">Credit approval reason<Input name="creditReason" maxLength={500} /></Label>
            <Label className="block">Price approval reason<Input name="priceReason" maxLength={500} /></Label>
          </>}
          {action === 'cancel' && Number(selected.advanceBalance) > 0 && <p className="text-sm">Advance refund {money(selected.advanceBalance)}</p>}
          <Button type="submit" disabled={busy}>{action === 'cancel' ? 'Record cancellation' : action === 'invoice' ? 'Post final invoice' : 'Confirm update'}</Button>
          <Button type="button" variant="ghost" onClick={() => setAction(null)}>Back</Button>
        </form>}
        {selected.payments.length > 0 && <ul className="text-sm">{selected.payments.map((row) => <li key={row.id}>{row.reference} · {row.direction === 'IN' ? 'Advance' : 'Advance refund'} · {tenderNames[row.method]} · {money(row.amount)}</li>)}</ul>}
        {selected.history.length > 0 && <details className="text-sm"><summary>Order history</summary><ul className="mt-2 space-y-1">
          {selected.history.map((row) => <li key={row.id}>{formatIndianDate(row.recordedAt)} · {row.event.replaceAll('_', ' ').toLowerCase()} {row.note}</li>)}
        </ul></details>}
      </Card>}
      <Card className="overflow-x-auto p-3">
        <div className="mb-3 flex flex-wrap gap-3">
          <Input aria-label="Search quotations and orders" placeholder="Search customer or reference" className="max-w-sm" value={query} onChange={(event) => setQuery(event.target.value)} />
          <select aria-label="Order status" className="rounded border px-2" value={status} onChange={(event) => setStatus(event.target.value)}><option value="">All statuses</option>
            {Object.entries(statusNames).map(([name, label]) => <option key={name} value={name}>{label}</option>)}
          </select>
        </div>
        <Table>
          <TableHeader><TableRow><TableHead>Reference</TableHead><TableHead>Customer</TableHead><TableHead>Status</TableHead><TableHead>Delivery</TableHead><TableHead>Total</TableHead><TableHead>Action</TableHead></TableRow></TableHeader>
          <TableBody>{orders.map((row) => <TableRow key={row.id}>
            <TableCell>{row.orderReference ?? row.quotationReference}</TableCell><TableCell>{row.customer.name}</TableCell><TableCell>{statusNames[row.status]}</TableCell>
            <TableCell>{row.deliveryDate ? formatIndianDate(row.deliveryDate) : '—'}</TableCell><TableCell>{money(row.totalAmount)}</TableCell>
            <TableCell><Button size="sm" variant="outline" disabled={busy} onClick={() => void selectOrder(row.id)}>Open</Button></TableCell>
          </TableRow>)}</TableBody>
        </Table>
      </Card>
      {picking && <CustomerPicker isAdmin={isAdmin} allowCreate onClose={() => setPicking(false)} onSelect={(value) => { setCustomer(value); setPicking(false) }} />}
      {selected && advance && <RecordPaymentDialog title="Record order advance" reference={selected.orderReference ?? selected.quotationReference}
        eligible={selected.remainingAmount} onClose={() => setAdvance(false)} onSaved={() => { setAdvance(false); setRevision((count) => count + 1) }}
        submit={async (tender, note, key) => {
          const saved = await orderService.advance(selected.id, tender, note, key)
          setSelected(saved)
          return saved.payments[saved.payments.length - 1]
        }} />}
      <InvoicePrintModal open={!!sale} onOpenChange={(open) => { if (!open) setSale(null) }} transaction={sale} settings={settings} />
    </div>
  )
}

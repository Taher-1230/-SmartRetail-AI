import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { CustomerPicker } from '@/components/business/CustomerPicker'
import { RecordPaymentDialog } from '@/components/business/RecordPaymentDialog'
import { PageHeader } from '@/components/shared/PageHeader'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Input, Label } from '@/components/ui/input'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { useApp } from '@/hooks/useApp'
import { useToast } from '@/hooks/useToast'
import { businessService, tenderNames, type CustomerStatement, type CollectionTarget, type RecordedPayment } from '@/services/businessService'
import { downloadBusinessCsv, downloadBusinessPdf } from '@/utils/businessExports'
import { formatIndianDate, formatINR } from '@/utils/formatters'

const money = (value: string | null) => value === null ? '—' : formatINR(Number(value), true)
const statuses = { HISTORICAL: 'Historical', PAID: 'Settled', PARTIAL: 'Partially paid', UNPAID: 'Unpaid' }

export function UdhaarPage() {
  const { user } = useApp()
  const { showToast } = useToast()
  const [params, setParams] = useSearchParams()
  const customerId = params.get('customerId')
  const [statement, setStatement] = useState<CustomerStatement | null>(null)
  const [selecting, setSelecting] = useState(false)
  const [error, setError] = useState('')
  const [start, setStart] = useState('')
  const [end, setEnd] = useState('')
  const [updated, setUpdated] = useState(0)
  const [receipt, setReceipt] = useState<RecordedPayment | null>(null)
  const [collecting, setCollecting] = useState<{ target: CollectionTarget; reference: string; eligible: string } | null>(null)

  useEffect(() => {
    if (!customerId) return
    const request = new AbortController()
    void businessService.statement(customerId, start, end, request.signal).then(
      (value) => { if (!request.signal.aborted) { setStatement(value); setError('') } },
      (cause: unknown) => {
        if (!request.signal.aborted) {
          setStatement(null)
          setError(cause instanceof Error ? cause.message : 'Unable to load the account statement.')
        }
      },
    )
    return () => request.abort()
  }, [customerId, start, end, updated])

  const account = statement?.customer.id === customerId ? statement : null

  function saveStatement(kind: 'csv' | 'pdf') {
    if (!account) return
    const columns = ['Date', 'Reference', 'Type', 'Amount (INR)', 'Outstanding (INR)']
    const rows = [
      ...account.invoices.map((item) => [item.effectiveDate, item.reference, 'Invoice', item.total, item.settlement.outstanding ?? '']),
      ...account.returns.map((item) => [item.effectiveDate, item.reference, 'Return', item.total, '']),
      ...account.payments.map((item) => [formatIndianDate(item.recordedAt), item.reference, tenderNames[item.method], item.amount, '']),
      ...account.openingBalances.map((item) => [item.effectiveDate, item.reference, 'Opening balance', item.originalAmount, item.outstanding]),
    ]
    const base = account.customer.reference + '-statement'
    if (kind === 'csv') downloadBusinessCsv(base + '.csv', [columns, ...rows])
    else void downloadBusinessPdf(base + '.pdf', 'Customer statement', [
      account.customer.name + ' · ' + account.customer.reference,
      'Outstanding INR ' + account.outstanding + ' · Overdue INR ' + account.overdue,
    ], columns, rows).catch(() => showToast({ variant: 'error', title: 'PDF export failed' }))
  }

  return (
    <div className="space-y-4">
      <PageHeader title="Udhaar" description="Check customer balances, record collections, and download statements."
        actions={<Button onClick={() => setSelecting(true)}>{account ? 'Change customer' : 'Select customer'}</Button>} />
      {error && <p className="text-sm text-red-700" role="alert">{error}</p>}
      {selecting && <CustomerPicker isAdmin={user?.role === 'admin'} onClose={() => setSelecting(false)} onSelect={(customer) => {
        setParams({ customerId: customer.id })
        setError('')
        setReceipt(null)
        setSelecting(false)
      }} />}
      {account && (
        <>
          <Card className="grid gap-3 p-4 sm:grid-cols-3">
            <div><p className="font-semibold">{account.customer.name}</p><p className="text-sm text-slate-600">{account.customer.reference} · {account.customer.phone}</p></div>
            <div><p className="text-sm text-slate-600">Total outstanding</p><p className="font-semibold">{money(account.outstanding)}</p></div>
            <div><p className="text-sm text-slate-600">Overdue</p><p className="font-semibold">{money(account.overdue)}</p></div>
          </Card>
          <div className="flex flex-wrap items-end gap-3">
            <Label className="block">From<Input type="date" value={start} max={end || undefined} onChange={(event) => setStart(event.target.value)} /></Label>
            <Label className="block">Through<Input type="date" value={end} min={start || undefined} onChange={(event) => setEnd(event.target.value)} /></Label>
            <Button variant="outline" onClick={() => saveStatement('csv')}>Statement CSV</Button>
            <Button variant="outline" onClick={() => saveStatement('pdf')}>Statement PDF</Button>
          </div>
          {receipt && <Card className="flex flex-wrap items-center justify-between gap-2 p-3" role="status">
            <p>Received {money(receipt.amount)} · {receipt.reference}</p>
            <Button size="sm" variant="outline" onClick={() => void downloadBusinessPdf(
              receipt.reference + '.pdf', 'Customer payment receipt', [account.customer.name, receipt.reference, formatIndianDate(receipt.recordedAt)],
              ['Method', 'Amount (INR)', 'Notes'], [[tenderNames[receipt.method], receipt.amount, receipt.note]],
            ).catch(() => showToast({ variant: 'error', title: 'Receipt export failed' }))}>Receipt PDF</Button>
          </Card>}
          <Card className="overflow-x-auto">
            <div className="p-3"><h2 className="font-semibold">Invoices and verified opening balances</h2><p className="text-sm text-slate-600">Billed {money(account.salesTotal)} · Returns {money(account.returnsTotal)}</p></div>
            <Table>
              <TableHeader><TableRow><TableHead>Reference</TableHead><TableHead>Date</TableHead><TableHead>Status</TableHead><TableHead>Original</TableHead><TableHead>Outstanding</TableHead><TableHead>Action</TableHead></TableRow></TableHeader>
              <TableBody>
                {account.openingBalances.map((row) => <TableRow key={row.id}>
                  <TableCell>{row.reference}</TableCell><TableCell>{formatIndianDate(row.effectiveDate)}</TableCell><TableCell>Opening balance</TableCell>
                  <TableCell>{money(row.originalAmount)}</TableCell><TableCell>{money(row.outstanding)}</TableCell>
                  <TableCell>{Number(row.outstanding) > 0 && <Button size="sm" onClick={() => setCollecting({ target: { reconciliationId: row.id }, reference: row.reference, eligible: row.outstanding })}>Collect</Button>}</TableCell>
                </TableRow>)}
                {account.invoices.map((row) => <TableRow key={row.id}>
                  <TableCell>{row.reference}</TableCell><TableCell>{formatIndianDate(row.effectiveDate)}</TableCell><TableCell>{row.overdue ? 'Overdue' : statuses[row.settlement.status]}</TableCell>
                  <TableCell>{money(row.total)}</TableCell><TableCell>{money(row.settlement.outstanding)}</TableCell>
                  <TableCell>{row.settlement.outstanding && Number(row.settlement.outstanding) > 0 && <Button size="sm" onClick={() => setCollecting({ target: { saleId: row.id }, reference: row.reference, eligible: row.settlement.outstanding! })}>Collect</Button>}</TableCell>
                </TableRow>)}
              </TableBody>
            </Table>
          </Card>
          <Card className="grid gap-4 p-3 sm:grid-cols-2">
            <section>
              <h2 className="font-semibold">Payment history</h2>
              <ul className="mt-2 space-y-2 text-sm">
                {account.payments.map((row) => <li key={row.id}>{formatIndianDate(row.recordedAt)} · {row.reference} · {tenderNames[row.method]} · {row.direction === 'OUT' ? 'Refund ' : ''}{money(row.amount)}</li>)}
                {account.payments.length === 0 && <li>No payments in this period.</li>}
              </ul>
            </section>
            <section>
              <h2 className="font-semibold">Return history</h2>
              <ul className="mt-2 space-y-2 text-sm">
                {account.returns.map((row) => <li key={row.id}>{formatIndianDate(row.effectiveDate)} · {row.reference} · {money(row.total)}</li>)}
                {account.returns.length === 0 && <li>No returns in this period.</li>}
              </ul>
            </section>
          </Card>
          {collecting && <RecordPaymentDialog title="Record collection" reference={collecting.reference} eligible={collecting.eligible}
            onClose={() => setCollecting(null)} onSaved={(saved) => { setReceipt(saved); setCollecting(null); setUpdated((value) => value + 1) }}
            submit={(tender, note, key) => businessService.recordCollection(account.customer.id, collecting.target, tender, note, key)} />}
        </>
      )}
    </div>
  )
}

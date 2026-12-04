import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { RecordPaymentDialog } from '@/components/business/RecordPaymentDialog'
import { PageHeader } from '@/components/shared/PageHeader'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { useToast } from '@/hooks/useToast'
import { businessService, purchaseSettlementLabels, tenderNames, type RecordedPayment, type SupplierStatement } from '@/services/businessService'
import type { Purchase } from '@/types'
import { downloadBusinessCsv, downloadBusinessPdf } from '@/utils/businessExports'
import { formatIndianDate, formatINR } from '@/utils/formatters'

export function SupplierAccountPage() {
  const { supplierId = '' } = useParams()
  const { showToast } = useToast()
  const [statement, setStatement] = useState<SupplierStatement | null>(null)
  const [paying, setPaying] = useState<Purchase | null>(null)
  const [refresh, setRefresh] = useState(0)
  const [error, setError] = useState('')
  useEffect(() => {
    const request = new AbortController()
    void businessService.supplierStatement(supplierId, request.signal).then(
      (value) => { if (!request.signal.aborted) { setStatement(value); setError('') } },
      (cause: unknown) => { if (!request.signal.aborted) setError(cause instanceof Error ? cause.message : 'Unable to load supplier account.') },
    )
    return () => request.abort()
  }, [supplierId, refresh])

  function voucher(payment: RecordedPayment) {
    const columns = ['Purchase', 'Amount (INR)']
    const allocations = (payment.allocations ?? []).map((item) => [
      statement?.purchases.find((row) => row.id === item.purchaseId)?.purchaseRef ?? 'Purchase allocation', item.amount,
    ])
    void downloadBusinessPdf(payment.reference + '.pdf', 'Supplier payment voucher', [
      statement?.supplierName ?? '', payment.reference + ' · ' + formatIndianDate(payment.recordedAt),
      tenderNames[payment.method] + ' INR ' + payment.amount, payment.note,
    ], columns, allocations).catch(() => showToast({ variant: 'error', title: 'Voucher export failed' }))
  }

  function statementExport(pdf: boolean) {
    if (!statement) return
    const columns = ['Date', 'Reference', 'Status', 'Total (INR)', 'Outstanding (INR)']
    const rows = [
      ...statement.purchases.map((row) => [row.purchaseDate, row.purchaseRef,
        purchaseSettlementLabels[row.settlement?.status ?? 'UNKNOWN'], row.totalAmount, row.settlement?.outstanding ?? '']),
      ...statement.payments.map((row) => [formatIndianDate(row.recordedAt), row.reference, tenderNames[row.method], row.amount, '']),
    ]
    if (!pdf) downloadBusinessCsv('supplier-statement.csv', [columns, ...rows])
    else void downloadBusinessPdf('supplier-statement.pdf', 'Supplier statement', [
      statement.supplierName, 'Verified outstanding INR ' + statement.outstanding,
    ], columns, rows).catch(() => showToast({ variant: 'error', title: 'Statement PDF export failed' }))
  }

  return (
    <div className="space-y-4">
      <PageHeader title={statement?.supplierName ?? 'Supplier account'} description="Review verified balances, purchase dates and payment vouchers."
        actions={statement && <><Button variant="outline" onClick={() => statementExport(false)}>Statement CSV</Button>
          <Button variant="outline" onClick={() => statementExport(true)}>Statement PDF</Button></>} />
      {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
      {!statement && !error && <p role="status">Loading supplier account…</p>}
      {statement && <>
        <Card className="grid gap-3 p-4 sm:grid-cols-3">
          <p>Verified outstanding <strong>{formatINR(Number(statement.outstanding), true)}</strong></p>
          <p>Overdue <strong>{formatINR(Number(statement.overdue), true)}</strong></p>
          <p>Unreconciled historical bills <strong>{statement.unreconciled}</strong></p>
        </Card>
        <Card className="overflow-x-auto">
          <Table>
            <TableHeader><TableRow><TableHead>Purchase</TableHead><TableHead>Due</TableHead><TableHead>Payment status</TableHead><TableHead>Outstanding</TableHead><TableHead>Action</TableHead></TableRow></TableHeader>
            <TableBody>{statement.purchases.map((row) => <TableRow key={row.id}>
              <TableCell>{row.purchaseRef}<p className="text-xs text-slate-500">{row.supplierInvoiceNumber}</p></TableCell>
              <TableCell>{row.settlement?.dueDate ? formatIndianDate(row.settlement.dueDate) : '—'}</TableCell>
              <TableCell>{purchaseSettlementLabels[row.settlement?.status ?? 'UNKNOWN']}</TableCell>
              <TableCell>{row.settlement?.outstanding == null ? '—' : formatINR(Number(row.settlement.outstanding), true)}</TableCell>
              <TableCell>{Number(row.settlement?.outstanding ?? 0) > 0 && <Button size="sm" onClick={() => setPaying(row)}>Record payment</Button>}</TableCell>
            </TableRow>)}</TableBody>
          </Table>
        </Card>
        <Card className="space-y-2 p-4">
          <h2 className="font-semibold">Payment history</h2>
          {statement.payments.length === 0 && <p className="text-sm text-slate-500">No recorded supplier payments.</p>}
          {statement.payments.map((payment) => <div key={payment.id} className="flex flex-wrap items-center gap-3 text-sm">
            <span>{formatIndianDate(payment.recordedAt)} · {payment.reference} · {tenderNames[payment.method]} · {formatINR(Number(payment.amount), true)}</span>
            <Button size="sm" variant="outline" onClick={() => voucher(payment)}>Voucher PDF</Button>
          </div>)}
        </Card>
        {paying?.settlement?.outstanding && <RecordPaymentDialog title="Record supplier payment" reference={paying.purchaseRef}
          eligible={paying.settlement.outstanding} onClose={() => setPaying(null)}
          onSaved={(payment) => { setPaying(null); setRefresh((value) => value + 1); showToast({ variant: 'success', title: 'Payment recorded', description: payment.reference }) }}
          submit={(tender, note, key) => businessService.recordSupplierPayment(supplierId, paying.id, tender, note, key)} />}
      </>}
    </div>
  )
}

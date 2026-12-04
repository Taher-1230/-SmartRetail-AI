import { useEffect, useState } from 'react'
import { PageHeader } from '@/components/shared/PageHeader'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Input, Label } from '@/components/ui/input'
import { tenderNames } from '@/services/businessService'
import { operationsService, type FinancialReport } from '@/services/operationsService'
import { downloadBusinessCsv, downloadBusinessPdf } from '@/utils/businessExports'
import { businessToday, formatINR, formatIndianDate, formatIndianNumber } from '@/utils/formatters'

function startDate(days: number) {
  const date = new Date(businessToday() + 'T00:00:00Z')
  date.setUTCDate(date.getUTCDate() - days)
  return date.toISOString().slice(0, 10)
}

export function FinancialReportsPage() {
  const [range, setRange] = useState(() => ({ start: businessToday(), end: businessToday() }))
  const [report, setReport] = useState<FinancialReport | null>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    const request = new AbortController()
    void operationsService.report(range, request.signal).then(
      (value) => { if (!request.signal.aborted) { setReport(value); setError('') } },
      (cause: unknown) => {
        if (!request.signal.aborted) {
          setReport(null)
          setError(cause instanceof Error ? cause.message : 'Unable to load financial reports.')
        }
      },
    )
    return () => request.abort()
  }, [range])

  const incomeRows = report ? [
    ['Net sales revenue', report.revenue], ['Cost of goods sold', report.costOfGoodsSold], ['Gross profit', report.grossProfit],
    ['Operating expenses', report.operatingExpenses], ['Estimated operating profit', report.estimatedOperatingProfit],
    ['Capital expenditure', report.capitalExpenses], ['Collected sales GST', report.salesTax], ['Recorded purchase GST', report.purchaseTax],
  ] : []
  const balanceRows = report ? [
    ['Customer receivables', report.receivables], ['Supplier payables', report.payables], ['Refunds payable', report.refundPayable],
    ['Customer advances', report.customerAdvances], ['Inventory valuation', report.inventoryValuation],
  ] : []
  const periodMatches = report?.start === range.start && report?.end === range.end
  function exportReport(pdf: boolean) {
    if (!report || !periodMatches) return
    const columns = ['Measure', 'Amount (INR)']
    const rows = [...incomeRows, ...balanceRows,
      ...report.tenders.flatMap((row) => [[tenderNames[row.method] + ' received', row.received], [tenderNames[row.method] + ' paid', row.paid]]),
      ['Journal debits', report.journalDebits], ['Journal credits', report.journalCredits],
    ]
    if (!pdf) downloadBusinessCsv('financial-report.csv', [columns, ...rows])
    else void downloadBusinessPdf('financial-report.pdf', 'Financial report', [
      report.start + ' through ' + report.end, 'Outstanding balances and stock reflect the current ledger.',
    ], columns, rows).catch(() => setError('PDF export failed.'))
  }

  return (
    <div className="space-y-4">
      <PageHeader title="Financial Reports" description="Review posted income, expenses, balances, and recorded cash flow."
        actions={<><Button variant="outline" disabled={!periodMatches} onClick={() => exportReport(false)}>CSV</Button><Button variant="outline" disabled={!periodMatches} onClick={() => exportReport(true)}>PDF</Button></>} />
      <div className="flex flex-wrap items-end gap-3">
        <Label className="block">From<Input type="date" required value={range.start} max={range.end} onChange={(event) => setRange({ ...range, start: event.target.value })} /></Label>
        <Label className="block">Through<Input type="date" required value={range.end} min={range.start} onChange={(event) => setRange({ ...range, end: event.target.value })} /></Label>
        {[[0, 'Today'], [6, '7 days'], [29, '30 days']].map(([days, label]) => <Button key={days} variant="outline" onClick={() => setRange({ start: startDate(Number(days)), end: businessToday() })}>{label}</Button>)}
      </div>
      {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
      {report && <div className="grid gap-4 lg:grid-cols-2">
        <Card className="p-4">
          <h2 className="mb-2 font-semibold">Income and expenses for the selected dates</h2>
          <p className="mb-3 text-xs text-slate-600">Includes transactions recorded by the financial journal.</p>
          <dl className="space-y-2">{incomeRows.map(([label, value]) => <div key={label} className="flex justify-between gap-2 text-sm"><dt>{label}</dt><dd className="font-medium">{formatINR(Number(value), true)}</dd></div>)}</dl>
        </Card>
        <Card className="p-4">
          <h2 className="mb-2 font-semibold">Current balances</h2>
          <dl className="space-y-2">{balanceRows.map(([label, value]) => <div key={label} className="flex justify-between gap-2 text-sm"><dt>{label}</dt><dd className="font-medium">{formatINR(Number(value), true)}</dd></div>)}</dl>
          <p className="mt-2 text-sm">{formatIndianNumber(report.inventoryUnits)} stock units · {formatIndianNumber(report.unreconciledPurchases)} purchases awaiting payment verification</p>
          <p className="mt-2 text-sm">{report.expectedPhysicalCash != null ? 'Current expected physical cash ' + formatINR(Number(report.expectedPhysicalCash), true) :
            report.cashTrackingEnabled ? 'There is no open cash register.' : 'Cash tracking is disabled. Physical cash reports are incomplete.'}</p>
        </Card>
        <Card className="p-4">
          <h2 className="mb-2 font-semibold">Recorded flows by payment method</h2>
          <ul className="space-y-2 text-sm">{report.tenders.map((row) => <li key={row.method}>
            {tenderNames[row.method]} · Received {formatINR(Number(row.received), true)} · Paid {formatINR(Number(row.paid), true)}
          </li>)}</ul>
        </Card>
        <Card className="p-4">
          <h2 className="mb-2 font-semibold">Operating expenses by category</h2>
          <ul className="space-y-2 text-sm">{report.expenseCategories.map((row) => <li key={row.name}>{row.name} · {formatINR(Number(row.amount), true)}</li>)}</ul>
          {report.expenseCategories.length === 0 && <p className="text-sm text-slate-600">No operating expenses in this period.</p>}
        </Card>
        <Card className="p-4">
          <h2 className="mb-2 font-semibold">Net sales by customer type</h2>
          <ul className="space-y-2 text-sm">{report.salesSegments.map((row) => <li key={row.customerType}>
            {row.customerType === 'WHOLESALE' ? 'Wholesale' : 'Retail'} · {formatINR(Number(row.revenue), true)}
          </li>)}</ul>
        </Card>
        <Card className="p-4">
          <h2 className="mb-2 font-semibold">Upcoming deliveries in the next 30 days</h2>
          <ul className="space-y-2 text-sm">{report.upcomingDeliveries.map((row) => <li key={row.id}>
            {formatIndianDate(row.deliveryDate)} · {row.reference} · {row.customer}
          </li>)}</ul>
          {report.upcomingDeliveries.length === 0 && <p className="text-sm text-slate-600">No confirmed deliveries in this period.</p>}
        </Card>
        <Card className="p-4">
          <h2 className="mb-2 font-semibold">Current receivables aging</h2>
          <ul className="space-y-2 text-sm">{Object.entries(report.receivableAging).map(([label, value]) => <li key={label}>{label} · {formatINR(Number(value), true)}</li>)}</ul>
        </Card>
        <Card className="p-4">
          <h2 className="mb-2 font-semibold">Current payables aging</h2>
          <ul className="space-y-2 text-sm">{Object.entries(report.payableAging).map(([label, value]) => <li key={label}>{label} · {formatINR(Number(value), true)}</li>)}</ul>
        </Card>
      </div>}
    </div>
  )
}

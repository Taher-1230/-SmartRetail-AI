import { useEffect, useRef, useState, type FormEvent } from 'react'
import { PageHeader } from '@/components/shared/PageHeader'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Input, Label } from '@/components/ui/input'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { useApp } from '@/hooks/useApp'
import { tenderNames } from '@/services/businessService'
import { operationsService, type Expense, type ExpenseCategory, type ExpenseInput } from '@/services/operationsService'
import type { PaymentMethod } from '@/types'
import { downloadBusinessCsv, downloadBusinessPdf } from '@/utils/businessExports'
import { businessToday, formatIndianDate, formatINR } from '@/utils/formatters'

export function ExpensesPage() {
  const { user } = useApp()
  const isAdmin = user?.role === 'admin'
  const [rows, setRows] = useState<Expense[]>([])
  const [categories, setCategories] = useState<ExpenseCategory[] | null>(null)
  const [filter, setFilter] = useState({ start: '', end: '', categoryId: '' })
  const [revision, setRevision] = useState(0)
  const [correction, setCorrection] = useState<Expense | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const retry = useRef<{ body: string; key: string } | null>(null)

  useEffect(() => {
    const request = new AbortController()
    void Promise.all([operationsService.expenses(filter, request.signal), operationsService.categories(request.signal)]).then(
      ([entries, items]) => { if (!request.signal.aborted) { setRows(entries); setCategories(items); setError('') } },
      (cause: unknown) => { if (!request.signal.aborted) setError(cause instanceof Error ? cause.message : 'Unable to load expenses.') },
    )
    return () => request.abort()
  }, [filter, revision])

  async function save(event: FormEvent<HTMLFormElement>, action: 'expense' | 'category' | 'reverse') {
    event.preventDefault()
    const form = event.currentTarget
    const data = new FormData(form)
    const value = (key: string) => String(data.get(key) ?? '').trim()
    const input: ExpenseInput = {
      categoryId: value('category'), amount: value('amount'), description: value('description'), payee: value('payee'),
      kind: value('kind') as ExpenseInput['kind'], method: value('method') as PaymentMethod, effectiveDate: value('date'),
    }
    const body = JSON.stringify({ action, input, correctionId: correction?.id, category: value('name'), reason: value('reason') })
    const key = retry.current?.body === body ? retry.current.key : crypto.randomUUID()
    retry.current = { body, key }
    setBusy(true)
    setError('')
    try {
      if (action === 'expense') await operationsService.recordExpense(input, key)
      if (action === 'category') await operationsService.makeCategory(value('name'), key)
      if (action === 'reverse' && correction) await operationsService.reverseExpense(correction.id, value('reason'), key)
      form.reset()
      retry.current = null
      setCorrection(null)
      setRevision((current) => current + 1)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to save the expense record.')
    } finally {
      setBusy(false)
    }
  }

  function exportRows(pdf: boolean) {
    const columns = ['Date', 'Reference', 'Category', 'Type', 'Method', 'Amount (INR)', 'Description']
    const data = rows.map((row) => [row.effectiveDate, row.reference, row.category.name,
      row.reversesId ? 'Reversal' : row.kind === 'OPERATING' ? 'Operating' : 'Capital',
      tenderNames[row.method], row.reversesId ? '-' + row.amount : row.amount, row.description])
    if (!pdf) downloadBusinessCsv('expenses.csv', [columns, ...data])
    else void downloadBusinessPdf('expenses.pdf', 'Expense history', [], columns, data).catch(() => setError('PDF export failed.'))
  }

  const reversed = new Set(rows.flatMap((row) => row.reversesId ? [row.reversesId] : []))
  const total = rows.reduce((sum, row) => sum + (row.reversesId ? -1 : 1) * Math.round(Number(row.amount) * 100), 0)
  return (
    <div className="space-y-4">
      <PageHeader title="Expenses" description="Record operating expenses and capital expenditure."
        actions={categories && <><Button variant="outline" onClick={() => exportRows(false)}>CSV</Button><Button variant="outline" onClick={() => exportRows(true)}>PDF</Button></>} />
      {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
      {categories && <>
        <Card className="space-y-3 p-4">
          <h2 className="font-semibold">Record expense</h2>
          <form onSubmit={(event) => void save(event, 'expense')} className="grid items-end gap-3 sm:grid-cols-3">
            <Label className="block">Category<select name="category" className="mt-1 block w-full rounded border p-2" required defaultValue="">
              <option value="">Choose category</option>
              {categories.map((category) => <option key={category.id} value={category.id}>{category.name}</option>)}
            </select></Label>
            <Label className="block">Type<select name="kind" className="mt-1 block w-full rounded border p-2"><option value="OPERATING">Operating</option><option value="CAPITAL">Capital</option></select></Label>
            <Label className="block">Date<Input type="date" name="date" required max={businessToday()} defaultValue={businessToday()} /></Label>
            <Label className="block">Amount (₹)<Input type="number" name="amount" min="0.01" step="0.01" required /></Label>
            <Label className="block">Payment method<select name="method" className="mt-1 block w-full rounded border p-2">
              {Object.entries(tenderNames).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </select></Label>
            <Label className="block">Payee<Input name="payee" maxLength={150} /></Label>
            <Label className="block sm:col-span-2">Description<Input name="description" required minLength={3} maxLength={500} /></Label>
            <Button type="submit" disabled={busy}>Record expense</Button>
          </form>
          {isAdmin && <form onSubmit={(event) => void save(event, 'category')} className="flex flex-wrap items-end gap-2 border-t pt-3">
            <Label className="block">New category<Input name="name" required maxLength={100} /></Label>
            <Button type="submit" variant="outline" disabled={busy}>Add category</Button>
          </form>}
        </Card>
        <Card className="overflow-x-auto p-3">
          <div className="mb-3 flex flex-wrap items-end gap-3">
            <Label className="block">From<Input type="date" value={filter.start} max={filter.end || undefined} onChange={(event) => setFilter({ ...filter, start: event.target.value })} /></Label>
            <Label className="block">Through<Input type="date" value={filter.end} min={filter.start || undefined} onChange={(event) => setFilter({ ...filter, end: event.target.value })} /></Label>
            <Label className="block">Filter category<select className="mt-1 block rounded border p-2" value={filter.categoryId} onChange={(event) => setFilter({ ...filter, categoryId: event.target.value })}>
              <option value="">All categories</option>
              {categories.map((category) => <option key={category.id} value={category.id}>{category.name}</option>)}
            </select></Label>
            <strong className="ml-auto">Net recorded {formatINR(total / 100, true)}</strong>
          </div>
          {correction && <form onSubmit={(event) => void save(event, 'reverse')} className="mb-3 flex flex-wrap items-end gap-3 rounded border border-amber-200 p-3">
            <Label className="block">Reason for reversing {correction.reference}<Input name="reason" required minLength={3} maxLength={500} /></Label>
            <Button type="submit" disabled={busy}>Record reversal</Button>
            <Button type="button" disabled={busy} variant="outline" onClick={() => setCorrection(null)}>Cancel</Button>
          </form>}
          <Table>
            <TableHeader><TableRow><TableHead>Reference</TableHead><TableHead>Date</TableHead><TableHead>Category</TableHead><TableHead>Amount</TableHead><TableHead>Payment</TableHead><TableHead>Description</TableHead>{isAdmin && <TableHead>Action</TableHead>}</TableRow></TableHeader>
            <TableBody>{rows.map((row) => <TableRow key={row.id}>
              <TableCell>{row.reference}{row.reversesId && <p className="text-xs text-amber-800">Reversal</p>}</TableCell>
              <TableCell>{formatIndianDate(row.effectiveDate)}</TableCell><TableCell>{row.category.name}<p className="text-xs text-slate-500">{row.kind === 'CAPITAL' ? 'Capital' : 'Operating'}</p></TableCell>
              <TableCell>{formatINR((row.reversesId ? -1 : 1) * Number(row.amount), true)}</TableCell><TableCell>{tenderNames[row.method]}</TableCell>
              <TableCell>{row.description}{row.payee && <p className="text-xs text-slate-500">{row.payee}</p>}</TableCell>
              {isAdmin && <TableCell>{!row.reversesId && !reversed.has(row.id) && <Button size="sm" variant="outline" onClick={() => setCorrection(row)}>Reverse</Button>}</TableCell>}
            </TableRow>)}</TableBody>
          </Table>
          {rows.length === 0 && <p className="p-2 text-sm text-slate-600">No expenses in this period.</p>}
        </Card>
      </>}
    </div>
  )
}

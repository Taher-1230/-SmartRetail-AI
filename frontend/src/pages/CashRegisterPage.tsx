import { useEffect, useRef, useState, type FormEvent } from 'react'
import { PageHeader } from '@/components/shared/PageHeader'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Input, Label } from '@/components/ui/input'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { useApp } from '@/hooks/useApp'
import { movementLabels, operationsService, type CashMovementKind, type RegisterOverview } from '@/services/operationsService'
import { formatIndianDate, formatINR, formatIndianDateTime } from '@/utils/formatters'

const cash = (amount: string | null) => amount === null ? '—' : formatINR(Number(amount), true)
const eventLabels: Record<string, string> = {
  ...movementLabels, SALE_TENDER: 'Cash from a sale', CUSTOMER_COLLECTION: 'Udhaar collection', RETURN_REFUND: 'Refund',
  SUPPLIER_PAYMENT: 'Supplier payment', EXPENSE_RECORDED: 'Expense', EXPENSE_REVERSED: 'Expense reversal',
}

export function CashRegisterPage() {
  const { user } = useApp()
  const isAdmin = user?.role === 'admin'
  const [data, setData] = useState<RegisterOverview | null>(null)
  const [range, setRange] = useState({ start: '', end: '' })
  const [kind, setKind] = useState<CashMovementKind>('DEPOSIT')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [version, setVersion] = useState(0)
  const retry = useRef<{ body: string; key: string } | null>(null)

  useEffect(() => {
    const request = new AbortController()
    void operationsService.register(range, request.signal).then(
      (value) => { if (!request.signal.aborted) { setData(value); setError('') } },
      (cause: unknown) => { if (!request.signal.aborted) setError(cause instanceof Error ? cause.message : 'Unable to load the cash register.') },
    )
    return () => request.abort()
  }, [range, version])

  async function submit(event: FormEvent<HTMLFormElement>, action: 'open' | 'close' | 'movement') {
    event.preventDefault()
    const form = event.currentTarget
    const fields = new FormData(form)
    const amount = String(fields.get('amount') ?? '')
    const note = String(fields.get('note') ?? '').trim()
    const sessionId = data?.active?.id
    const corrects = String(fields.get('adjusts') ?? '') || undefined
    const body = JSON.stringify({ action, amount, note, kind, sessionId, corrects })
    const key = retry.current?.body === body ? retry.current.key : crypto.randomUUID()
    retry.current = { body, key }
    setBusy(true)
    setError('')
    try {
      if (action === 'open') await operationsService.openRegister(amount, key)
      if (action === 'close' && sessionId) await operationsService.closeRegister(sessionId, amount, note, key)
      if (action === 'movement') await operationsService.recordMovement(kind, amount, note, corrects, key)
      retry.current = null
      form.reset()
      setVersion((value) => value + 1)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to record the register activity.')
    } finally {
      setBusy(false)
    }
  }

  async function toggleTracking() {
    if (!data) return
    setBusy(true)
    try {
      await operationsService.setCashTracking(!data.enabled)
      setVersion((value) => value + 1)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to change cash tracking.')
    } finally {
      setBusy(false)
    }
  }

  const register = data?.active
  return (
    <div className="space-y-4">
      <PageHeader title="Cash Register" description="Track physical cash and count the till at closing."
        actions={isAdmin && data && <Button variant="outline" disabled={busy || !!register} onClick={() => void toggleTracking()}>
          {data.enabled ? 'Disable tracking' : 'Enable cash tracking'}
        </Button>} />
      {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
      {data && !data.enabled && <p className="rounded border border-amber-200 bg-amber-50 p-3 text-sm">Cash tracking is disabled. Expected physical cash is unavailable.</p>}
      {data?.enabled && !register && <Card className="p-4">
        <form className="flex flex-wrap items-end gap-3" onSubmit={(event) => void submit(event, 'open')}>
          <Label className="block">Opening cash (₹)<Input name="amount" required type="number" min="0" step="0.01" /></Label>
          <Button type="submit" disabled={busy}>Open register</Button>
        </form>
      </Card>}
      {register && <>
        <Card className="space-y-3 p-4">
          <h2 className="font-semibold">Open register</h2>
          <p className="text-sm">{formatIndianDateTime(register.openedAt)} · {register.openedByName}</p>
          <p>Opening cash <strong>{cash(register.openingBalance)}</strong> · Expected cash <strong>{cash(register.expectedCash)}</strong></p>
          <form className="flex flex-wrap items-end gap-3" onSubmit={(event) => void submit(event, 'close')}>
            <Label className="block">Counted cash (₹)<Input name="amount" required type="number" min="0" step="0.01" /></Label>
            <Label className="block">Closing notes<Input name="note" maxLength={500} /></Label>
            <Button type="submit" disabled={busy}>Close register</Button>
          </form>
        </Card>
        <Card className="space-y-3 p-4">
          <h2 className="font-semibold">Record a cash movement</h2>
          <form className="flex flex-wrap items-end gap-3" onSubmit={(event) => void submit(event, 'movement')}>
            <Label className="block">Movement<select className="mt-1 block rounded border p-2" value={kind} onChange={(event) => setKind(event.target.value as CashMovementKind)}>
              {Object.entries(movementLabels).filter(([value]) => isAdmin || value === 'DEPOSIT' || value === 'WITHDRAWAL')
                .map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </select></Label>
            {kind.startsWith('CORRECTION_') && <Label className="block">Closed session<select name="adjusts" className="mt-1 block rounded border p-2" required defaultValue="">
              <option value="">Select session</option>
              {data?.history.map((row) => <option key={row.id} value={row.id}>{formatIndianDateTime(row.closedAt ?? row.openedAt)} · {row.openedByName}</option>)}
            </select></Label>}
            <Label className="block">Movement amount (₹)<Input name="amount" required type="number" min="0.01" step="0.01" /></Label>
            <Label className="block">Movement reason<Input name="note" required minLength={3} maxLength={500} /></Label>
            <Button type="submit" disabled={busy}>Record movement</Button>
          </form>
          <ul className="max-h-56 space-y-2 overflow-auto text-sm">
            {register.movements.map((row) => <li key={row.id}>{eventLabels[row.eventType] ?? row.eventType} · {row.direction === 'IN' ? '+' : '−'}{cash(row.amount)} {row.note && '· ' + row.note}</li>)}
          </ul>
        </Card>
      </>}
      {data && <Card className="overflow-x-auto p-3">
        <div className="flex flex-wrap items-end gap-3 py-2"><h2 className="mr-auto font-semibold">Closing history</h2>
          <Label className="block">From<Input type="date" max={range.end || undefined} value={range.start} onChange={(event) => setRange({ ...range, start: event.target.value })} /></Label>
          <Label className="block">Through<Input type="date" min={range.start || undefined} value={range.end} onChange={(event) => setRange({ ...range, end: event.target.value })} /></Label>
        </div>
        <Table>
          <TableHeader><TableRow><TableHead>Business date</TableHead><TableHead>Opened by</TableHead><TableHead>Closed by</TableHead><TableHead>Opening</TableHead><TableHead>Expected</TableHead><TableHead>Counted</TableHead><TableHead>Variance</TableHead><TableHead>Notes</TableHead></TableRow></TableHeader>
          <TableBody>{data.history.map((row) => <TableRow key={row.id}>
            <TableCell>{formatIndianDate(row.businessDate)}</TableCell><TableCell>{row.openedByName}</TableCell><TableCell>{row.closedByName}</TableCell>
            <TableCell>{cash(row.openingBalance)}</TableCell><TableCell>{cash(row.expectedCash)}</TableCell><TableCell>{cash(row.actualCash)}</TableCell><TableCell>{cash(row.variance)}</TableCell><TableCell>{row.closingNote}</TableCell>
          </TableRow>)}</TableBody>
        </Table>
      </Card>}
    </div>
  )
}

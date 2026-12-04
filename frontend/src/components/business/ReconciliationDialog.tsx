import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input, Label } from '@/components/ui/input'
import { businessService, type Reconciliation, type ReconciliationStatus, type ReconciliationTarget } from '@/services/businessService'
import { businessToday, formatIndianDate, formatINR } from '@/utils/formatters'

const labels: Record<ReconciliationStatus, string> = {
  OPENING: 'Verified opening balance',
  PAID: 'Historically settled',
  PARTIAL: 'Partially outstanding',
  UNPAID: 'Fully outstanding',
  REVERSED: 'Reconciliation reversed',
}

interface Props {
  target: ReconciliationTarget
  label: string
  onClose: () => void
  onSaved?: () => void
}

export function ReconciliationDialog({ target, label, onClose, onSaved }: Props) {
  const [history, setHistory] = useState<Reconciliation[] | null>(null)
  const [status, setStatus] = useState<ReconciliationStatus>('customerId' in target ? 'OPENING' : 'PARTIAL')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const retry = useRef<{ body: string; key: string } | null>(null)
  const customerId = 'customerId' in target ? target.customerId : null
  const purchaseId = 'purchaseId' in target ? target.purchaseId : null
  const isZero = status === 'PAID' || status === 'REVERSED'
  const latest = history?.[0]
  const statuses: ReconciliationStatus[] = customerId ? ['OPENING'] : ['PARTIAL', 'UNPAID', 'PAID']
  if (latest && latest.status !== 'REVERSED') statuses.push('REVERSED')

  useEffect(() => {
    const request = new AbortController()
    const source = customerId ? { customerId } : { purchaseId: purchaseId! }
    void businessService.reconciliation(source, request.signal).then(
      (rows) => { if (!request.signal.aborted) setHistory(rows) },
      (cause: unknown) => {
        if (!request.signal.aborted) setError(cause instanceof Error ? cause.message : 'Unable to load reconciliation history.')
      },
    )
    return () => request.abort()
  }, [customerId, purchaseId])

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    const body = {
      ...target, status, outstanding: isZero ? '0' : String(data.get('amount')),
      sourceReference: String(data.get('source')), reason: String(data.get('reason')),
      effectiveDate: String(data.get('date')),
    }
    const serialized = JSON.stringify(body)
    const key = retry.current?.body === serialized ? retry.current.key : crypto.randomUUID()
    retry.current = { body: serialized, key }
    setSaving(true)
    setError('')
    try {
      const record = await businessService.recordReconciliation(body, key)
      setHistory((rows) => [record, ...(rows ?? [])])
      onSaved?.()
      onClose()
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to record the reconciliation.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <Dialog open onOpenChange={(open) => { if (!open && !saving) onClose() }}>
      <DialogContent className="max-h-[90vh] overflow-auto">
        <DialogHeader>
          <DialogTitle>Reconcile {label}</DialogTitle>
          <DialogDescription>Record verified history from a supplier bill, receipt, or existing customer ledger.</DialogDescription>
        </DialogHeader>
        {history ? (
          <>
            {history.length > 0 ? (
              <ul aria-label="Reconciliation history" className="max-h-44 space-y-2 overflow-y-auto text-sm">
                {history.map((record) => (
                  <li key={record.id} className="rounded border border-slate-200 p-2">
                    <p className="font-medium">{labels[record.status]} · {formatINR(Number(record.outstanding), true)}</p>
                    <p>{formatIndianDate(record.effectiveDate)} · {record.sourceReference}</p>
                    <p className="text-slate-600">{record.reason}</p>
                  </li>
                ))}
              </ul>
            ) : <p className="text-sm font-medium text-amber-900">No verified balance on record.</p>}
            <form onSubmit={(event) => void save(event)} className="space-y-3">
              <Label className="block">
                Verified status
                <select className="mt-1 block w-full rounded border p-2" value={status} onChange={(event) => setStatus(event.target.value as ReconciliationStatus)}>
                  {statuses.map((value) => <option key={value} value={value}>{labels[value]}</option>)}
                </select>
              </Label>
              {!isZero && <Label className="block">Outstanding amount (₹)<Input name="amount" type="number" min={status === 'OPENING' ? '0' : '0.01'} step="0.01" required /></Label>}
              <Label className="block">Effective date<Input name="date" type="date" required min={latest?.effectiveDate} max={businessToday()} defaultValue={businessToday()} /></Label>
              <Label className="block">Source reference<Input name="source" required maxLength={120} /></Label>
              <Label className="block">Supporting notes<Input name="reason" required minLength={3} maxLength={500} /></Label>
              <DialogFooter><Button type="submit" disabled={saving}>{saving ? 'Recording…' : 'Record verification'}</Button></DialogFooter>
            </form>
          </>
        ) : !error && <p role="status">Loading history…</p>}
        {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
      </DialogContent>
    </Dialog>
  )
}

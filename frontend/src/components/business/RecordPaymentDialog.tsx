import { useRef, useState, type FormEvent } from 'react'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input, Label } from '@/components/ui/input'
import { tenderNames, type RecordedPayment } from '@/services/businessService'
import type { PaymentMethod, TenderInput } from '@/types'
import { formatINR } from '@/utils/formatters'

interface Props {
  title: string
  reference: string
  eligible: string
  requireNote?: boolean
  onClose: () => void
  onSaved: (saved: RecordedPayment) => void
  submit: (tender: TenderInput, note: string, key: string) => Promise<RecordedPayment>
}

export function RecordPaymentDialog({ title, reference, eligible, requireNote = false, onClose, onSaved, submit }: Props) {
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const retry = useRef<{ body: string; key: string } | null>(null)

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    const tender = { method: String(data.get('method')) as PaymentMethod, amount: String(data.get('amount')) }
    const note = String(data.get('note')).trim()
    const body = JSON.stringify({ tender, note })
    const key = retry.current?.body === body ? retry.current.key : crypto.randomUUID()
    retry.current = { body, key }
    setSaving(true)
    setError('')
    try {
      onSaved(await submit(tender, note, key))
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to record payment.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <Dialog open onOpenChange={(open) => { if (!open && !saving) onClose() }}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          <DialogDescription>{reference} · Eligible amount {formatINR(Number(eligible), true)}</DialogDescription>
        </DialogHeader>
        <form onSubmit={(event) => void save(event)} className="space-y-3">
          <Label className="block">Amount (₹)<Input name="amount" type="number" min="0.01" max={eligible} step="0.01" required /></Label>
          <Label className="block">Payment method<select name="method" className="mt-1 block w-full rounded border p-2">
            {Object.entries(tenderNames).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
          </select></Label>
          <Label className="block">Notes<Input name="note" maxLength={500} required={requireNote} minLength={requireNote ? 3 : undefined} /></Label>
          {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
          <DialogFooter>
            <Button variant="outline" type="button" onClick={onClose} disabled={saving}>Cancel</Button>
            <Button type="submit" disabled={saving}>{saving ? 'Recording…' : 'Record payment'}</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

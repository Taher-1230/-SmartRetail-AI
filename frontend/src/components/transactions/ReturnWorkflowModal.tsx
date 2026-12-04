import { useRef, useState } from 'react'
import { Loader2, RotateCcw, Search } from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input, Label } from '@/components/ui/input'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { useApp } from '@/hooks/useApp'
import { useToast } from '@/hooks/useToast'
import { ApiClientError } from '@/services/apiClient'
import { returnService } from '@/services/returnService'
import type { PaymentMethod, ReturnCondition, ReturnableSaleLookup, SalesReturn } from '@/types'
import { formatINR } from '@/utils/formatters'

interface ReturnWorkflowModalProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  initialInvoice?: string
  onCompleted: (created: SalesReturn) => void
}

export function ReturnWorkflowModal({
  open,
  onOpenChange,
  initialInvoice = '',
  onCompleted,
}: ReturnWorkflowModalProps) {
  const { refreshAll } = useApp()
  const { showToast } = useToast()

  const [invoiceQuery, setInvoiceQuery] = useState(initialInvoice)
  const [lookingUp, setLookingUp] = useState(false)
  const [saleLookup, setSaleLookup] = useState<ReturnableSaleLookup | null>(null)
  const [qtyMap, setQtyMap] = useState<Record<string, number>>({})
  const [condMap, setCondMap] = useState<Record<string, ReturnCondition>>({})
  const [refundMethod, setRefundMethod] = useState<PaymentMethod>('Cash')
  const [refundLater, setRefundLater] = useState(false)
  const retry = useRef<{ key: string; body: string } | null>(null)
  const [reason, setReason] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')

  const handleSearch = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!invoiceQuery.trim()) return
    setError('')
    setLookingUp(true)
    try {
      const data = await returnService.lookupByInvoice(invoiceQuery)
      setSaleLookup(data)
      setRefundMethod(data.paymentMethod === 'Split' || data.paymentMethod === 'Credit' ? 'Cash' : data.paymentMethod)
      setRefundLater(data.paymentMethod === 'Split' || data.paymentMethod === 'Credit')
      const qInit: Record<string, number> = {}
      const cInit: Record<string, ReturnCondition> = {}
      for (const item of data.items) {
        qInit[item.saleItemId] = 0
        cInit[item.saleItemId] = 'RESELLABLE'
      }
      setQtyMap(qInit)
      setCondMap(cInit)
    } catch (err) {
      setSaleLookup(null)
      setError(err instanceof ApiClientError ? err.message : 'Invoice lookup failed.')
    } finally {
      setLookingUp(false)
    }
  }

  const selectedLines =
    saleLookup?.items
      .filter((item) => (qtyMap[item.saleItemId] ?? 0) > 0)
      .map((item) => ({
        saleItemId: item.saleItemId,
        quantity: qtyMap[item.saleItemId],
        condition: condMap[item.saleItemId] ?? 'RESELLABLE',
      })) ?? []

  const handleSubmit = async () => {
    if (!saleLookup || selectedLines.length === 0) return
    if (reason.trim().length < 3) {
      setError('Please enter a return reason (min 3 characters).')
      return
    }
    setError('')
    setSubmitting(true)
    try {
      const body = {
        saleId: saleLookup.saleId,
        refundMethod: refundLater ? undefined : refundMethod,
        refundPayments: refundLater ? [] : undefined,
        reason: reason.trim(),
        items: selectedLines,
      }
      const serialized = JSON.stringify(body)
      const key = retry.current?.body === serialized ? retry.current.key : crypto.randomUUID()
      retry.current = { body: serialized, key }
      const created = await returnService.createReturn({ ...body, idempotencyKey: key })
      retry.current = null
      await refreshAll()
      showToast({
        variant: 'success',
        title: `Return ${created.returnNumber} recorded`,
        description: `Credit ${formatINR(created.totalRefund, true)} · Paid back ${formatINR(Number(created.refundedAmount ?? created.totalRefund), true)}`,
      })
      onCompleted(created)
      onOpenChange(false)
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : 'Could not process return.')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-2xl max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>Process Sales Return & Recorded Refund</DialogTitle>
          <DialogDescription>
            Accept a resellable or damaged return. The return first reduces any unpaid invoice balance.
          </DialogDescription>
        </DialogHeader>

        <form onSubmit={handleSearch} className="flex gap-2">
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <Input
              aria-label="Invoice number"
              value={invoiceQuery}
              onChange={(e) => setInvoiceQuery(e.target.value)}
              placeholder="Enter Invoice Number (e.g., JC-20261202-0001)"
              className="pl-9 font-mono text-xs"
            />
          </div>
          <Button type="submit" variant="secondary" disabled={lookingUp}>
            {lookingUp ? <Loader2 className="h-4 w-4 animate-spin" /> : 'Lookup Invoice'}
          </Button>
        </form>

        {error && (
          <p role="alert" className="rounded border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
            {error}
          </p>
        )}

        {saleLookup && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2 rounded border border-slate-200 bg-slate-50 px-3 py-2 text-xs">
              <div>
                <span className="font-mono font-semibold text-slate-900">
                  {saleLookup.invoiceNumber}
                </span>{' '}
                · {saleLookup.customerName}
              </div>
              <Badge variant="outline">Orig. {formatINR(saleLookup.totalAmount)}</Badge>
            </div>

            <div className="divide-y divide-slate-100 rounded border border-slate-200">
              {saleLookup.items.map((item) => (
                <div key={item.saleItemId} className="grid gap-2 p-3 sm:grid-cols-12 items-center text-xs">
                  <div className="sm:col-span-5">
                    <p className="font-medium text-slate-900">{item.productName}</p>
                    <p className="text-[11px] text-slate-500">
                      Sold: {item.originalQuantity} · Returned: {item.alreadyReturnedQuantity} ·{' '}
                      <strong className="text-slate-800">
                        Max Returnable: {item.remainingReturnableQuantity}
                      </strong>
                    </p>
                  </div>
                  <div className="sm:col-span-3">
                    <Label className="text-[10px] text-slate-500">Return Qty</Label>
                    <Input
                      type="number"
                      min={0}
                      max={item.remainingReturnableQuantity}
                      disabled={item.remainingReturnableQuantity === 0}
                      value={qtyMap[item.saleItemId] ?? 0}
                      onChange={(e) => {
                        const val = Math.max(
                          0,
                          Math.min(item.remainingReturnableQuantity, Number(e.target.value) || 0),
                        )
                        setQtyMap((prev) => ({ ...prev, [item.saleItemId]: val }))
                      }}
                    />
                  </div>
                  <div className="sm:col-span-4">
                    <Label className="text-[10px] text-slate-500">Item Condition</Label>
                    <Select
                      value={condMap[item.saleItemId] ?? 'RESELLABLE'}
                      disabled={item.remainingReturnableQuantity === 0}
                      onValueChange={(v) =>
                        setCondMap((prev) => ({ ...prev, [item.saleItemId]: v as ReturnCondition }))
                      }
                    >
                      <SelectTrigger>
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value="RESELLABLE">Resellable (Restock)</SelectItem>
                        <SelectItem value="DAMAGED">Damaged (Write-Off)</SelectItem>
                      </SelectContent>
                    </Select>
                  </div>
                </div>
              ))}
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-1">
                <Label htmlFor="ret-method">Recorded Refund Method</Label>
                <Select disabled={refundLater} value={refundMethod} onValueChange={(v) => setRefundMethod(v as PaymentMethod)}>
                  <SelectTrigger id="ret-method">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="Cash">Cash (Recorded)</SelectItem>
                    <SelectItem value="UPI">UPI (Recorded)</SelectItem>
                    <SelectItem value="Card">Card (Recorded)</SelectItem>
                    <SelectItem value="BankTransfer">Bank transfer</SelectItem>
                  </SelectContent>
                </Select>
              </div>
              <Label className="flex items-center gap-2"><input type="checkbox" checked={refundLater} onChange={(event) => setRefundLater(event.target.checked)} /> Record any refund later</Label>
              <div className="space-y-1">
                <Label htmlFor="ret-reason">Return Reason</Label>
                <Input
                  id="ret-reason"
                  placeholder="e.g., Size mismatch, zip defect..."
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                />
              </div>
            </div>
          </div>
        )}

        <DialogFooter>
          <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
            Close
          </Button>
          <Button
            type="button"
            disabled={submitting || selectedLines.length === 0}
            onClick={() => void handleSubmit()}
          >
            {submitting ? <Loader2 className="h-4 w-4 animate-spin" /> : <RotateCcw className="h-4 w-4" />}
            Confirm Return & Refund
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

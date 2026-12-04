import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { CheckCircle2, ClipboardList, Download, Loader2, Plus, Trash2 } from 'lucide-react'
import { ReconciliationDialog } from '@/components/business/ReconciliationDialog'
import { EmptyState } from '@/components/shared/EmptyState'
import { PageHeader } from '@/components/shared/PageHeader'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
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
import { Switch } from '@/components/ui/switch'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { useApp } from '@/hooks/useApp'
import { useToast } from '@/hooks/useToast'
import { ApiClientError } from '@/services/apiClient'
import { importExportService } from '@/services/importExportService'
import { purchaseService } from '@/services/purchaseService'
import { supplierService } from '@/services/supplierService'
import { purchaseSettlementLabels, tenderNames } from '@/services/businessService'
import type { PaymentMethod, Purchase, Supplier } from '@/types'
import { businessToday, formatIndianDate, formatINR } from '@/utils/formatters'

interface LineDraft {
  productId: string
  quantityReceived: number
  unitPurchaseCost: number
  taxRate: number
}

export function PurchasesPage() {
  const { user, products, refreshAll } = useApp()
  const { showToast } = useToast()
  const isAdmin = user?.role === 'admin'

  const [purchases, setPurchases] = useState<Purchase[]>([])
  const [suppliers, setSuppliers] = useState<Supplier[]>([])
  const [loading, setLoading] = useState(isAdmin)
  const [confirmingId, setConfirmingId] = useState<string | null>(null)
  const [reconciling, setReconciling] = useState<Purchase | null>(null)

  const [createOpen, setCreateOpen] = useState(false)
  const [supplierId, setSupplierId] = useState('')
  const [supplierInvoiceNumber, setSupplierInvoiceNumber] = useState('')
  const [purchaseDate, setPurchaseDate] = useState(businessToday)
  const [notes, setNotes] = useState('')
  const [paymentDue, setPaymentDue] = useState('')
  const [initialAmount, setInitialAmount] = useState('')
  const [initialMethod, setInitialMethod] = useState<PaymentMethod>('BankTransfer')
  const retry = useRef<{ body: string; key: string } | null>(null)
  const [confirmNow, setConfirmNow] = useState(true)
  const [lines, setLines] = useState<LineDraft[]>([])
  const [saving, setSaving] = useState(false)
  const [formError, setFormError] = useState('')

  useEffect(() => {
    if (!isAdmin) return
    let cancelled = false
    Promise.all([purchaseService.listPurchases(), supplierService.listSuppliers()])
      .then(([poList, supList]) => {
        if (!cancelled) {
          setPurchases(poList)
          setSuppliers(supList)
        }
      })
      .finally(() => {
        if (!cancelled) {
          setLoading(false)
        }
      })
    return () => {
      cancelled = true
    }
  }, [isAdmin])

  const openCreate = () => {
    setSupplierId(suppliers[0]?.id ?? '')
    setSupplierInvoiceNumber('')
    setPurchaseDate(businessToday())
    setPaymentDue('')
    setInitialAmount('')
    retry.current = null
    setNotes('')
    setConfirmNow(true)
    setFormError('')
    const firstProd = products[0]
    setLines(
      firstProd
        ? [
            {
              productId: firstProd.id,
              quantityReceived: 10,
              unitPurchaseCost: firstProd.purchasePrice ?? 100,
              taxRate: firstProd.taxRate ?? 0,
            },
          ]
        : [],
    )
    setCreateOpen(true)
  }

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault()
    setFormError('')
    if (!supplierId || lines.length === 0) {
      setFormError('Select a supplier and add at least one product line.')
      return
    }
    setSaving(true)
    try {
      const payload = {
        supplierId, supplierInvoiceNumber, purchaseDate, notes, confirmImmediately: confirmNow,
        paymentDueDate: paymentDue || undefined,
        payments: confirmNow && Number(initialAmount) > 0 ? [{ method: initialMethod, amount: initialAmount }] : undefined,
        items: lines,
      }
      const serialized = JSON.stringify(payload)
      const key = retry.current?.body === serialized ? retry.current.key : crypto.randomUUID()
      retry.current = { body: serialized, key }
      const created = await purchaseService.createPurchase(payload, key)
      retry.current = null
      setPurchases((prev) => [created, ...prev])
      await refreshAll()
      setCreateOpen(false)
      showToast({
        variant: 'success',
        title: `Purchase ${created.purchaseRef} saved`,
        description:
          created.status === 'CONFIRMED'
            ? 'Inventory incremented atomically and WAC updated.'
            : 'Saved as draft.',
      })
    } catch (err) {
      setFormError(err instanceof ApiClientError ? err.message : 'Could not save purchase order.')
    } finally {
      setSaving(false)
    }
  }

  const handleConfirm = async (po: Purchase) => {
    setConfirmingId(po.id)
    try {
      const updated = await purchaseService.confirmPurchase(po.id)
      setPurchases((prev) => prev.map((row) => (row.id === updated.id ? updated : row)))
      await refreshAll()
      showToast({
        variant: 'success',
        title: `Confirmed ${updated.purchaseRef}`,
        description: 'Stock and weighted average costs updated.'
      })
    } catch (err) {
      showToast({
        variant: 'error',
        title: 'Confirmation blocked',
        description: err instanceof ApiClientError ? err.message : 'Could not confirm purchase.',
      })
    } finally {
      setConfirmingId(null)
    }
  }

  if (!isAdmin) {
    return (
      <div className="space-y-4">
        <PageHeader
          title="Purchases & Stock Receipts"
          description="Wholesale supplier purchase orders and weighted average cost tracking."
        />
        <Card className="p-6 text-xs text-amber-800 bg-amber-50 border-amber-200">
          Purchase orders and supplier cost ledgers are restricted to administrator accounts.
        </Card>
      </div>
    )
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Purchases & Stock Receipts"
        description="Record supplier bills, hold drafts, confirm stock receipts atomically, and compute Weighted Average Cost (WAC)."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Button
              variant="outline"
              onClick={() => void importExportService.exportData('purchases', 'xlsx')}
            >
              <Download className="h-4 w-4" />
              Export XLSX
            </Button>
            <Button onClick={openCreate} disabled={suppliers.length === 0 || products.length === 0}>
              <Plus className="h-4 w-4" />
              New Purchase Order
            </Button>
          </div>
        }
      />

      <Card className="overflow-hidden">
        {loading ? (
          <div className="flex items-center justify-center p-8 text-xs text-slate-500">
            <Loader2 className="mr-2 h-4 w-4 animate-spin" />
            Loading purchases...
          </div>
        ) : purchases.length === 0 ? (
          <div className="p-6">
            <EmptyState
              icon={ClipboardList}
              title="No purchase orders yet"
              description="Add a supplier first, then create a purchase draft or confirm stock receipts directly."
            />
          </div>
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Purchase Ref</TableHead>
                <TableHead>Supplier & Bill No.</TableHead>
                <TableHead>Date</TableHead>
                <TableHead>Items</TableHead>
                <TableHead className="text-right">Total Cost</TableHead>
                <TableHead>Status</TableHead>
                <TableHead className="text-right">Action</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {purchases.map((po) => (
                <TableRow key={po.id}>
                  <TableCell className="font-mono text-xs font-semibold text-slate-900">
                    {po.purchaseRef}
                  </TableCell>
                  <TableCell>
                    <p className="text-sm font-medium text-slate-900">{po.supplierName}</p>
                    <p className="text-xs text-slate-500">
                      {po.supplierInvoiceNumber ? `Inv ${po.supplierInvoiceNumber}` : 'No invoice no.'}
                    </p>
                  </TableCell>
                  <TableCell className="text-xs text-slate-600">
                    {formatIndianDate(po.purchaseDate)}
                  </TableCell>
                  <TableCell className="text-xs text-slate-600">
                    {po.items.length} SKU(s) ·{' '}
                    {po.items.reduce((s, i) => s + i.quantityReceived, 0)} units
                  </TableCell>
                  <TableCell className="tabular-nums text-right font-semibold text-slate-900">
                    {formatINR(po.totalAmount)}
                  </TableCell>
                  <TableCell>
                    <Badge variant={po.status === 'CONFIRMED' ? 'default' : 'secondary'}>
                      {po.status}
                    </Badge>
                    {po.status === 'CONFIRMED' && <p className="mt-1 text-xs">{purchaseSettlementLabels[po.settlement?.status ?? 'UNKNOWN']}{po.settlement?.outstanding != null ? ' · ' + formatINR(Number(po.settlement.outstanding), true) : ''}</p>}
                  </TableCell>
                  <TableCell className="text-right">
                    {po.status === 'DRAFT' ? (
                      <Button
                        size="sm"
                        disabled={confirmingId === po.id}
                        onClick={() => void handleConfirm(po)}
                      >
                        {confirmingId === po.id ? (
                          <Loader2 className="h-3.5 w-3.5 animate-spin" />
                        ) : (
                          <CheckCircle2 className="h-3.5 w-3.5" />
                        )}
                        Confirm Receipt
                      </Button>
                    ) : (
                      <div className="flex flex-wrap justify-end gap-2">
                        {(!po.settlement || po.settlement.status === 'UNKNOWN' || po.settlement.historicalStatus) && <Button size="sm" variant="outline" onClick={() => setReconciling(po)}>Verify payment status</Button>}
                        <Link className="self-center text-xs font-semibold text-emerald-800 underline" to={'/suppliers/' + po.supplierId + '/account'}>Supplier account</Link>
                      </div>
                    )}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </Card>

      {reconciling && <ReconciliationDialog target={{ purchaseId: reconciling.id }} label={reconciling.purchaseRef} onClose={() => setReconciling(null)}
        onSaved={() => { void purchaseService.listPurchases().then(setPurchases).catch(() => showToast({ variant: 'error', title: 'Unable to refresh purchases' })) }} />}
      <Dialog open={createOpen} onOpenChange={setCreateOpen}>
        <DialogContent className="max-w-2xl max-h-[90vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle>Record Supplier Purchase</DialogTitle>
            <DialogDescription>
              Confirmed receipts atomically lock SKUs, increase stock, log PURCHASE movements, and compute Weighted Average Cost.
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleCreate} className="space-y-4">
            {formError && (
              <p role="alert" className="rounded border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
                {formError}
              </p>
            )}

            <div className="grid gap-3 sm:grid-cols-3">
              <div className="space-y-1">
                <Label htmlFor="po-sup">Supplier</Label>
                <Select value={supplierId} onValueChange={setSupplierId}>
                  <SelectTrigger id="po-sup">
                    <SelectValue placeholder="Select supplier" />
                  </SelectTrigger>
                  <SelectContent>
                    {suppliers.map((s) => (
                      <SelectItem key={s.id} value={s.id}>
                        {s.name}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-1">
                <Label htmlFor="po-inv">Supplier Invoice No.</Label>
                <Input
                  id="po-inv"
                  placeholder="Optional bill no."
                  value={supplierInvoiceNumber}
                  onChange={(e) => setSupplierInvoiceNumber(e.target.value)}
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="po-date">Purchase Date</Label>
                <Input
                  id="po-date"
                  type="date"
                  value={purchaseDate}
                  onChange={(e) => setPurchaseDate(e.target.value)}
                  required
                />
              </div>
            </div>

            <div className="grid gap-3 sm:grid-cols-3">
              <Label className="block">Payment due date<Input type="date" min={purchaseDate} value={paymentDue} onChange={(event) => setPaymentDue(event.target.value)} /></Label>
              {confirmNow && <>
                <Label className="block">Initial payment (₹)<Input type="number" min="0" step="0.01" value={initialAmount} onChange={(event) => setInitialAmount(event.target.value)} /></Label>
                <Label className="block">Payment method<select className="mt-1 block w-full rounded border p-2" value={initialMethod} onChange={(event) => setInitialMethod(event.target.value as PaymentMethod)}>
                  {Object.entries(tenderNames).map(([method, label]) => <option key={method} value={method}>{label}</option>)}
                </select></Label>
              </>}
            </div>
            <div className="space-y-2 rounded-md border border-slate-200 p-3">
              <div className="flex items-center justify-between">
                <Label>Received Line Items</Label>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  onClick={() => {
                    const p = products[0]
                    if (!p) return
                    setLines((prev) => [
                      ...prev,
                      {
                        productId: p.id,
                        quantityReceived: 5,
                        unitPurchaseCost: p.purchasePrice ?? 100,
                        taxRate: p.taxRate ?? 0,
                      },
                    ])
                  }}
                >
                  <Plus className="h-3.5 w-3.5" />
                  Add Item
                </Button>
              </div>

              {lines.map((line, idx) => (
                <div key={idx} className="grid gap-2 sm:grid-cols-12 items-end border-t border-slate-100 pt-2">
                  <div className="sm:col-span-5">
                    <Label className="text-[11px]">Product</Label>
                    <Select
                      value={line.productId}
                      onValueChange={(pid) => {
                        const prod = products.find((p) => p.id === pid)
                        setLines((prev) =>
                          prev.map((l, i) =>
                            i === idx
                              ? {
                                  ...l,
                                  productId: pid,
                                  unitPurchaseCost: prod?.purchasePrice ?? l.unitPurchaseCost,
                                }
                              : l,
                          ),
                        )
                      }}
                    >
                      <SelectTrigger>
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        {products.map((p) => (
                          <SelectItem key={p.id} value={p.id}>
                            {p.sku} — {p.name}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  </div>
                  <div className="sm:col-span-2">
                    <Label className="text-[11px]">Qty</Label>
                    <Input
                      type="number"
                      min={1}
                      value={line.quantityReceived}
                      onChange={(e) =>
                        setLines((prev) =>
                          prev.map((l, i) =>
                            i === idx ? { ...l, quantityReceived: Math.max(1, Number(e.target.value) || 1) } : l,
                          ),
                        )
                      }
                    />
                  </div>
                  <div className="sm:col-span-2">
                    <Label className="text-[11px]">Unit Cost (₹)</Label>
                    <Input
                      type="number"
                      step="0.01"
                      min={0.01}
                      value={line.unitPurchaseCost}
                      onChange={(e) =>
                        setLines((prev) =>
                          prev.map((l, i) =>
                            i === idx ? { ...l, unitPurchaseCost: Number(e.target.value) || 0 } : l,
                          ),
                        )
                      }
                    />
                  </div>
                  <div className="sm:col-span-2">
                    <Label className="text-[11px]">Tax %</Label>
                    <Input
                      type="number"
                      step="0.01"
                      min={0}
                      max={28}
                      value={line.taxRate}
                      onChange={(e) =>
                        setLines((prev) =>
                          prev.map((l, i) =>
                            i === idx ? { ...l, taxRate: Number(e.target.value) || 0 } : l,
                          ),
                        )
                      }
                    />
                  </div>
                  <div className="sm:col-span-1 flex justify-end">
                    <Button
                      type="button"
                      variant="ghost"
                      size="icon"
                      disabled={lines.length === 1}
                      onClick={() => setLines((prev) => prev.filter((_, i) => i !== idx))}
                    >
                      <Trash2 className="h-4 w-4 text-red-600" />
                    </Button>
                  </div>
                </div>
              ))}
            </div>

            <div className="flex items-center justify-between rounded-md border border-slate-200 bg-slate-50 px-3 py-2">
              <span className="text-xs font-medium text-slate-800">
                Confirm stock receipt immediately (otherwise save as Draft)
              </span>
              <Switch checked={confirmNow} onCheckedChange={setConfirmNow} />
            </div>

            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setCreateOpen(false)}>
                Cancel
              </Button>
              <Button type="submit" disabled={saving}>
                {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                {confirmNow ? 'Create & Confirm Stock' : 'Save Purchase Draft'}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  )
}

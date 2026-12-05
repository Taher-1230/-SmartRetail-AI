import { useEffect, useMemo, useState } from 'react'
import {
  AlertCircle,
  Download,
  FileText,
  Loader2,
  Printer,
  Receipt,
  RotateCcw,
  Search,
} from 'lucide-react'
import { InvoicePrintModal } from '@/components/pos/InvoicePrintModal'
import { EmptyState } from '@/components/shared/EmptyState'
import { PageHeader } from '@/components/shared/PageHeader'
import { ReturnWorkflowModal } from '@/components/transactions/ReturnWorkflowModal'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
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
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { useApp } from '@/hooks/useApp'
import { ApiClientError } from '@/services/apiClient'
import { importExportService } from '@/services/importExportService'
import { returnService } from '@/services/returnService'
import { businessService } from '@/services/businessService'
import { RecordPaymentDialog } from '@/components/business/RecordPaymentDialog'
import { transactionService } from '@/services/transactionService'
import type { DateRangePreset, SalesReturn, Transaction } from '@/types'
import { downloadBusinessPdf } from '@/utils/businessExports'
import { formatIndianDateTime, formatINR } from '@/utils/formatters'

export function TransactionsPage({ initialTab = 'sales' }: { initialTab?: 'sales' | 'returns' }) {
  const { user, transactions, settings } = useApp()
  const isAdmin = user?.role === 'admin'

  const [query, setQuery] = useState('')
  const [paymentFilter, setPaymentFilter] = useState<string>('all')
  const [range, setRange] = useState<DateRangePreset>('90d')
  const [excludeDemo, setExcludeDemo] = useState(false)
  const [rows, setRows] = useState<Transaction[]>(transactions)
  const [returnsList, setReturnsList] = useState<SalesReturn[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [selectedTxn, setSelectedTxn] = useState<Transaction | null>(null)
  const [returnModalOpen, setReturnModalOpen] = useState(false)
  const [returnSeedInvoice, setReturnSeedInvoice] = useState('')
  const [selectedReturn, setSelectedReturn] = useState<SalesReturn | null>(null)
  const [refunding, setRefunding] = useState<SalesReturn | null>(null)
  const [refundRevision, setRefundRevision] = useState(0)

  useEffect(() => {
    let active = true
    ;(async () => {
      setLoading(true)
      setError(null)
      try {
        const [salesRes, retRes] = await Promise.all([
          transactionService.listSales({
            q: query,
            paymentMethod: paymentFilter,
            range,
            excludeDemo,
          }),
          returnService.listReturns(excludeDemo).catch(() => [] as SalesReturn[]),
        ])
        if (!active) return
        setRows(salesRes)
        setReturnsList(retRes)
      } catch (err) {
        if (!active) return
        setError(
          err instanceof ApiClientError
            ? err.message
            : 'Unable to load transactions from backend.',
        )
      } finally {
        if (active) setLoading(false)
      }
    })()
    return () => {
      active = false
    }
  }, [query, paymentFilter, range, excludeDemo, transactions.length, refundRevision])

  const summary = useMemo(() => {
    const revenue = rows.reduce((sum, t) => sum + t.totalAmount, 0)
    const profit = rows.reduce((sum, t) => sum + (t.grossProfit ?? 0), 0)
    return { count: rows.length, revenue, profit }
  }, [rows])

  return (
    <div className="space-y-6">
      <PageHeader
        title="Transaction History & Returns"
        description="Inspect completed invoices, reprint A4/thermal receipts, and process auditable customer returns."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            {isAdmin && (
              <>
                <Button
                  variant="outline"
                  onClick={() => void importExportService.exportData('sales', 'xlsx', excludeDemo)}
                >
                  <Download className="h-4 w-4" />
                  Export Sales XLSX
                </Button>
                <Button
                  variant="secondary"
                  onClick={() => {
                    setReturnSeedInvoice('')
                    setReturnModalOpen(true)
                  }}
                >
                  <RotateCcw className="h-4 w-4" />
                  Process Return
                </Button>
              </>
            )}
            <div className="tabular-nums flex flex-wrap items-center gap-x-3 gap-y-1 rounded-md border border-slate-200 bg-white px-3.5 py-2 text-xs">
              {loading && <Loader2 className="h-3.5 w-3.5 animate-spin text-slate-400" />}
              <span className="text-slate-500">
                Showing <strong className="text-slate-900">{summary.count}</strong> bills
              </span>
              <span className="hidden text-slate-300 sm:inline">|</span>
              <span className="text-slate-500">
                Billed <strong className="text-slate-900">{formatINR(summary.revenue)}</strong>
              </span>
              {isAdmin && (
                <>
                  <span className="hidden text-slate-300 sm:inline">|</span>
                  <span className="text-slate-500">
                    Gross Profit <strong className="text-[#059669]">{formatINR(summary.profit)}</strong>
                  </span>
                </>
              )}
            </div>
          </div>
        }
      />

      {error && (
        <div
          role="alert"
          className="flex items-center gap-2 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-xs font-medium text-red-700"
        >
          <AlertCircle className="h-4 w-4 shrink-0" />
          {error}
        </div>
      )}

      <Tabs defaultValue={initialTab}>
        <TabsList>
          <TabsTrigger value="sales">Sales Invoices ({rows.length})</TabsTrigger>
          <TabsTrigger value="returns">Returns & Refunds ({returnsList.length})</TabsTrigger>
        </TabsList>

        <TabsContent value="sales" className="mt-4 space-y-4">
          <Card>
            <CardContent className="p-4">
              <div className="grid gap-3 md:grid-cols-12">
                <div className="relative md:col-span-5">
                  <Search className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-slate-400" />
                  <Input
                    value={query}
                    onChange={(e) => setQuery(e.target.value)}
                    placeholder="Search by invoice number, customer name, phone, or product..."
                    aria-label="Search transactions"
                    className="pl-9"
                  />
                </div>

                <div className="md:col-span-3">
                  <Select value={paymentFilter} onValueChange={setPaymentFilter}>
                    <SelectTrigger aria-label="Filter by payment method">
                      <SelectValue placeholder="All Payments" />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="all">All Payment Methods</SelectItem>
                      <SelectItem value="UPI">UPI</SelectItem>
                      <SelectItem value="Card">Card</SelectItem>
                      <SelectItem value="Cash">Cash</SelectItem>
                    </SelectContent>
                  </Select>
                </div>

                <div className="md:col-span-2">
                  <Select value={range} onValueChange={(v) => setRange(v as DateRangePreset)}>
                    <SelectTrigger aria-label="Filter by date range">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="7d">Last 7 Days</SelectItem>
                      <SelectItem value="30d">Last 30 Days</SelectItem>
                      <SelectItem value="90d">Last 90 Days</SelectItem>
                      <SelectItem value="all">All Time</SelectItem>
                    </SelectContent>
                  </Select>
                </div>

                <div className="flex items-center justify-end gap-2 md:col-span-2">
                  <Switch
                    id="txns-exclude-demo"
                    checked={excludeDemo}
                    onCheckedChange={setExcludeDemo}
                  />
                  <Label htmlFor="txns-exclude-demo" className="cursor-pointer text-xs text-slate-700">
                    Actual only
                  </Label>
                </div>
              </div>
            </CardContent>
          </Card>

          <Card className="min-w-0 overflow-hidden">
            {rows.length === 0 ? (
              <div className="p-6">
                <EmptyState
                  icon={Receipt}
                  title="No transactions found"
                  description="No invoices match your active search query, payment method, or date window."
                  action={
                    <Button
                      variant="outline"
                      onClick={() => {
                        setQuery('')
                        setPaymentFilter('all')
                        setRange('all')
                      }}
                    >
                      Reset Filters
                    </Button>
                  }
                />
              </div>
            ) : (
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Invoice</TableHead>
                    <TableHead>Date & Time</TableHead>
                    <TableHead>Customer</TableHead>
                    <TableHead>Items</TableHead>
                    <TableHead>Payment</TableHead>
                    <TableHead className="text-right">Total</TableHead>
                    {isAdmin && <TableHead className="text-right">Gross Profit</TableHead>}
                    <TableHead className="text-right">Actions</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {rows.map((txn) => {
                    const totalQty = txn.items.reduce((s, i) => s + i.quantity, 0)
                    return (
                      <TableRow key={txn.id}>
                        <TableCell className="whitespace-nowrap">
                          <p className="font-mono text-xs font-semibold text-slate-900">
                            {txn.invoiceNumber}
                          </p>
                          <div className="mt-0.5 flex flex-wrap items-center gap-1">
                            <Badge variant="outline" className="px-1 py-0 text-[9px]">
                              {txn.billType === 'TAX_INVOICE'
                                ? 'Tax Invoice'
                                : txn.billType === 'LEGACY_DEMO'
                                  ? 'Legacy Demo'
                                  : 'Retail Bill'}
                            </Badge>
                            {txn.isDemo && txn.billType !== 'LEGACY_DEMO' && (
                              <Badge variant="secondary" className="bg-amber-100 px-1 py-0 text-[9px] text-amber-800">
                                Test / Demo
                              </Badge>
                            )}
                          </div>
                        </TableCell>
                        <TableCell className="whitespace-nowrap text-xs text-slate-500">
                          {formatIndianDateTime(txn.createdAt)}
                        </TableCell>
                        <TableCell className="whitespace-nowrap text-sm text-slate-800">
                          <p>{txn.customerName}</p>
                          {txn.customerPhone && (
                            <p className="text-[11px] text-slate-400">{txn.customerPhone}</p>
                          )}
                        </TableCell>
                        <TableCell className="min-w-[200px] text-xs text-slate-600">
                          {totalQty} {totalQty === 1 ? 'unit' : 'units'} ({txn.items[0]?.productName}
                          {txn.items.length > 1 ? ` +${txn.items.length - 1} more` : ''})
                        </TableCell>
                        <TableCell className="whitespace-nowrap">
                          <Badge variant="secondary">{txn.paymentMethod === 'BankTransfer' ? 'Bank transfer' : txn.paymentMethod}</Badge>
                          {txn.settlement && txn.settlement.status !== 'HISTORICAL' && <p className="mt-1 text-xs text-slate-600">
                            {txn.settlement.status === 'PAID' ? 'Settled' : formatINR(Number(txn.settlement.outstanding), true) + ' outstanding'}
                          </p>}
                        </TableCell>
                        <TableCell className="tabular-nums whitespace-nowrap text-right font-semibold text-slate-900">
                          {formatINR(txn.totalAmount)}
                        </TableCell>
                        {isAdmin && (
                          <TableCell className="tabular-nums whitespace-nowrap text-right text-xs font-medium text-emerald-700">
                            {txn.grossProfit != null ? formatINR(txn.grossProfit) : '—'}
                          </TableCell>
                        )}
                        <TableCell className="whitespace-nowrap text-right">
                          <div className="inline-flex items-center gap-1">
                            <Button
                              size="sm"
                              variant="outline"
                              onClick={() => setSelectedTxn(txn)}
                            >
                              <FileText className="h-3.5 w-3.5" />
                              View
                            </Button>
                            {isAdmin && (
                              <Button
                                size="icon"
                                variant="ghost"
                                title="Process return for invoice"
                                aria-label={`Return ${txn.invoiceNumber}`}
                                onClick={() => {
                                  setReturnSeedInvoice(txn.invoiceNumber)
                                  setReturnModalOpen(true)
                                }}
                              >
                                <RotateCcw className="h-3.5 w-3.5 text-slate-600" />
                              </Button>
                            )}
                          </div>
                        </TableCell>
                      </TableRow>
                    )
                  })}
                </TableBody>
              </Table>
            )}
          </Card>
        </TabsContent>

        <TabsContent value="returns" className="mt-4">
          <Card className="overflow-hidden">
            {returnsList.length === 0 ? (
              <div className="p-6">
                <EmptyState
                  icon={RotateCcw}
                  title="No sales returns recorded"
                  description="Admin-approved partial or full returns linked to original invoices appear here."
                />
              </div>
            ) : (
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Return No.</TableHead>
                    <TableHead>Orig. Invoice</TableHead>
                    <TableHead>Date & Time</TableHead>
                    <TableHead>Reason</TableHead>
                    <TableHead>Refund Mode</TableHead>
                    <TableHead className="text-right">Total Refund</TableHead>
                    <TableHead className="text-right">Receipt</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {returnsList.map((ret) => (
                    <TableRow key={ret.id}>
                      <TableCell className="font-mono text-xs font-semibold text-slate-900">
                        {ret.returnNumber}
                      </TableCell>
                      <TableCell className="font-mono text-xs text-slate-600">
                        {ret.invoiceNumber}
                      </TableCell>
                      <TableCell className="text-xs text-slate-500">
                        {formatIndianDateTime(ret.createdAt)}
                      </TableCell>
                      <TableCell className="text-xs text-slate-700">{ret.reason}</TableCell>
                      <TableCell>
                        <Badge variant="secondary">{ret.refundMethod}</Badge>
                      </TableCell>
                      <TableCell className="tabular-nums text-right font-semibold text-red-700">
                        -{formatINR(ret.totalRefund)}
                      </TableCell>
                      <TableCell className="text-right">
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => setSelectedReturn(ret)}
                        >
                          <FileText className="h-3.5 w-3.5" />
                          Slip
                        </Button>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            )}
          </Card>
        </TabsContent>
      </Tabs>

      <InvoicePrintModal
        open={Boolean(selectedTxn)}
        onOpenChange={(open) => {
          if (!open) setSelectedTxn(null)
        }}
        transaction={selectedTxn}
        settings={settings}
      />

      <ReturnWorkflowModal
        key={returnSeedInvoice || 'return-lookup'}
        open={returnModalOpen}
        onOpenChange={setReturnModalOpen}
        initialInvoice={returnSeedInvoice}
        onCompleted={(created) => {
          setReturnsList((prev) => [created, ...prev])
          setSelectedReturn(created)
        }}
      />

      <Dialog
        open={Boolean(selectedReturn)}
        onOpenChange={(o) => {
          if (!o) setSelectedReturn(null)
        }}
      >
        <DialogContent className="max-w-md print:border-0 print:shadow-none">
          <DialogHeader className="no-print">
            <DialogTitle>Sales Return & Credit Slip</DialogTitle>
            <DialogDescription>
              Auditable return receipt linked to {selectedReturn?.invoiceNumber}.
            </DialogDescription>
          </DialogHeader>
          {selectedReturn && (
            <div className="space-y-3 rounded border border-slate-200 bg-white p-4 text-xs print:border-0 print:p-0">
              <div className="border-b border-dashed pb-2 text-center">
                <p className="font-bold text-slate-900">{settings.storeName}</p>
                <p className="text-[11px] uppercase tracking-wide text-slate-500">
                  Sales Return Credit Slip (Recorded Only)
                </p>
              </div>
              <div className="space-y-1">
                <div className="flex justify-between">
                  <span className="text-slate-500">Return No:</span>
                  <span className="font-mono font-semibold">{selectedReturn.returnNumber}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Original Invoice:</span>
                  <span className="font-mono">{selectedReturn.invoiceNumber}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Refund Mode:</span>
                  <span>{selectedReturn.refundMethod}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Reason:</span>
                  <span>{selectedReturn.reason}</span>
                </div>
              </div>
              <div className="divide-y divide-slate-100 border-t border-b py-2">
                {selectedReturn.items.map((item) => (
                  <div key={item.id} className="flex justify-between py-1">
                    <span>
                      {item.productName} × {item.quantity} ({item.condition})
                    </span>
                    <span className="tabular-nums font-medium">
                      {formatINR(item.lineRefundTotal)}
                    </span>
                  </div>
                ))}
              </div>
              <div className="flex justify-between text-sm font-bold text-slate-900">
                <span>Total credit</span>
                <span className="tabular-nums">{formatINR(selectedReturn.totalRefund, true)}</span>
              </div>
            </div>
          )}
          {selectedReturn?.receivableReduction != null && <div className="text-sm text-slate-700">
            <p>Applied to Udhaar {formatINR(Number(selectedReturn.receivableReduction), true)}</p>
            <p>Refund paid {formatINR(Number(selectedReturn.refundedAmount), true)}</p>
            <p>Refund pending {formatINR(Number(selectedReturn.refundOutstanding), true)}</p>
          </div>}
          <DialogFooter className="no-print">
            {isAdmin && selectedReturn && Number(selectedReturn.refundOutstanding) > 0 && <Button variant="outline" onClick={() => {
              setRefunding(selectedReturn)
              setSelectedReturn(null)
            }}>Record refund</Button>}
            <Button variant="outline" onClick={() => setSelectedReturn(null)}>
              Close
            </Button>
            {selectedReturn && (
              <Button
                variant="secondary"
                onClick={() =>
                  void downloadBusinessPdf(
                    `${selectedReturn.returnNumber}.pdf`,
                    `Sales Return Credit Slip ${selectedReturn.returnNumber}`,
                    [
                      `${settings.storeName} · Original Invoice ${selectedReturn.invoiceNumber}`,
                      `Date: ${formatIndianDateTime(selectedReturn.createdAt)} · Refund Mode: ${selectedReturn.refundMethod}`,
                      `Reason: ${selectedReturn.reason}`,
                      `Total Credit: Rs. ${Number(selectedReturn.totalRefund).toFixed(2)}`,
                    ],
                    ['Item', 'SKU', 'Condition', 'Qty', 'Credit'],
                    selectedReturn.items.map((item) => [
                      item.productName,
                      item.sku,
                      item.condition,
                      item.quantity,
                      Number(item.lineRefundTotal).toFixed(2),
                    ]),
                  )
                }
              >
                <Download className="h-4 w-4" />
                Save PDF
              </Button>
            )}
            <Button onClick={() => window.print()}>
              <Printer className="h-4 w-4" />
              Print Return Slip
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
      {refunding?.refundOutstanding && <RecordPaymentDialog title="Record refund" reference={refunding.returnNumber}
        eligible={refunding.refundOutstanding} requireNote onClose={() => setRefunding(null)}
        onSaved={() => { setRefunding(null); setRefundRevision((value) => value + 1) }}
        submit={(tender, note, key) => businessService.recordRefund(refunding.id, tender, note, key)} />}
    </div>
  )
}

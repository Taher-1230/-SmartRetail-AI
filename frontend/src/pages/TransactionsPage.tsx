import { useEffect, useMemo, useState } from 'react'
import { AlertCircle, FileText, Loader2, Receipt, Search } from 'lucide-react'
import { PrintableReceiptModal } from '@/components/pos/PrintableReceiptModal'
import { EmptyState } from '@/components/shared/EmptyState'
import { PageHeader } from '@/components/shared/PageHeader'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { useApp } from '@/hooks/useApp'
import { ApiClientError } from '@/services/apiClient'
import { transactionService } from '@/services/transactionService'
import type { DateRangePreset, Transaction } from '@/types'
import { formatIndianDateTime, formatINR } from '@/utils/formatters'

export function TransactionsPage() {
  const { transactions, settings } = useApp()
  const [query, setQuery] = useState('')
  const [paymentFilter, setPaymentFilter] = useState<string>('all')
  const [range, setRange] = useState<DateRangePreset>('90d')
  const [rows, setRows] = useState<Transaction[]>(transactions)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [selectedTxn, setSelectedTxn] = useState<Transaction | null>(null)

  useEffect(() => {
    let active = true
    ;(async () => {
      setLoading(true)
      setError(null)
      try {
        const res = await transactionService.listSales({
          q: query,
          paymentMethod: paymentFilter,
          range,
        })
        if (!active) return
        setRows(res)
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
  }, [query, paymentFilter, range, transactions.length])

  const summary = useMemo(() => {
    const revenue = rows.reduce((sum, t) => sum + t.totalAmount, 0)
    const profit = rows.reduce((sum, t) => sum + t.grossProfit, 0)
    return { count: rows.length, revenue, profit }
  }, [rows])

  return (
    <div className="space-y-6">
      <PageHeader
        title="Transaction History"
        description="Inspect completed invoices, payment modes, gross profit, and reprint customer receipts."
        actions={
          <div className="tabular-nums flex flex-wrap items-center gap-x-3 gap-y-1 rounded-md border border-slate-200 bg-white px-3.5 py-2 text-xs">
            {loading && <Loader2 className="h-3.5 w-3.5 animate-spin text-slate-400" />}
            <span className="text-slate-500">
              Showing <strong className="text-slate-900">{summary.count}</strong> bills
            </span>
            <span className="hidden text-slate-300 sm:inline">|</span>
            <span className="text-slate-500">
              Revenue <strong className="text-slate-900">{formatINR(summary.revenue)}</strong>
            </span>
            <span className="hidden text-slate-300 sm:inline">|</span>
            <span className="text-slate-500">
              Gross Profit <strong className="text-[#059669]">{formatINR(summary.profit)}</strong>
            </span>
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

      <Card>
        <CardContent className="p-4">
          <div className="grid gap-3 md:grid-cols-12">
            <div className="relative md:col-span-6">
              <Search className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-slate-400" />
              <Input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search by invoice number, customer name, or product..."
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

            <div className="md:col-span-3">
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
                <TableHead className="text-right">Gross Profit</TableHead>
                <TableHead className="text-right">Receipt</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((txn) => {
                const totalQty = txn.items.reduce((s, i) => s + i.quantity, 0)
                return (
                  <TableRow key={txn.id}>
                    <TableCell className="whitespace-nowrap font-mono text-xs font-semibold text-slate-900">
                      {txn.invoiceNumber}
                    </TableCell>
                    <TableCell className="whitespace-nowrap text-xs text-slate-500">
                      {formatIndianDateTime(txn.createdAt)}
                    </TableCell>
                    <TableCell className="whitespace-nowrap text-sm text-slate-800">
                      {txn.customerName}
                    </TableCell>
                    <TableCell className="min-w-[200px] text-xs text-slate-600">
                      {totalQty} {totalQty === 1 ? 'unit' : 'units'} ({txn.items[0]?.productName}
                      {txn.items.length > 1 ? ` +${txn.items.length - 1} more` : ''})
                    </TableCell>
                    <TableCell className="whitespace-nowrap">
                      <Badge variant="secondary">{txn.paymentMethod}</Badge>
                    </TableCell>
                    <TableCell className="tabular-nums whitespace-nowrap text-right font-semibold text-slate-900">
                      {formatINR(txn.totalAmount)}
                    </TableCell>
                    <TableCell className="tabular-nums whitespace-nowrap text-right text-xs font-medium text-emerald-700">
                      {formatINR(txn.grossProfit)}
                    </TableCell>
                    <TableCell className="whitespace-nowrap text-right">
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => setSelectedTxn(txn)}
                      >
                        <FileText className="h-3.5 w-3.5" />
                        View
                      </Button>
                    </TableCell>
                  </TableRow>
                )
              })}
            </TableBody>
          </Table>
        )}
      </Card>

      <PrintableReceiptModal
        open={Boolean(selectedTxn)}
        onOpenChange={(open) => {
          if (!open) setSelectedTxn(null)
        }}
        transaction={selectedTxn}
        settings={settings}
      />
    </div>
  )
}

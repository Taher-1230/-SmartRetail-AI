import { useMemo, useState } from 'react'
import { FileText, Receipt, Search } from 'lucide-react'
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
import type { DateRangePreset, Transaction } from '@/types'
import { filterTransactionsByRange } from '@/utils/calculations'
import { formatIndianDateTime, formatINR } from '@/utils/formatters'

export function TransactionsPage() {
  const { transactions, settings } = useApp()
  const [query, setQuery] = useState('')
  const [paymentFilter, setPaymentFilter] = useState<string>('all')
  const [range, setRange] = useState<DateRangePreset>('90d')
  const [selectedTxn, setSelectedTxn] = useState<Transaction | null>(null)

  const filteredTransactions = useMemo(() => {
    const byRange = filterTransactionsByRange(transactions, range)
    const q = query.trim().toLowerCase()
    return byRange.filter((txn) => {
      const matchesPayment = paymentFilter === 'all' || txn.paymentMethod === paymentFilter
      const matchesQuery =
        !q ||
        txn.invoiceNumber.toLowerCase().includes(q) ||
        txn.customerName.toLowerCase().includes(q) ||
        txn.items.some((item) => item.productName.toLowerCase().includes(q))
      return matchesPayment && matchesQuery
    })
  }, [transactions, range, paymentFilter, query])

  const summary = useMemo(() => {
    const revenue = filteredTransactions.reduce((sum, t) => sum + t.totalAmount, 0)
    const profit = filteredTransactions.reduce((sum, t) => sum + t.grossProfit, 0)
    return { count: filteredTransactions.length, revenue, profit }
  }, [filteredTransactions])

  return (
    <div className="space-y-6">
      <PageHeader
        title="Transaction History"
        description="Inspect completed invoices, payment modes, gross profit, and reprint customer receipts."
        actions={
          <div className="tabular-nums flex flex-wrap items-center gap-x-3 gap-y-1 rounded-md border border-slate-200 bg-white px-3.5 py-2 text-xs">
            <span className="text-slate-500">
              Showing <strong className="text-slate-900">{summary.count}</strong> bills
            </span>
            <span className="hidden text-slate-300 sm:inline">|</span>
            <span className="text-slate-500">
              Revenue <strong className="text-slate-900">{formatINR(summary.revenue)}</strong>
            </span>
            <span className="hidden text-slate-300 sm:inline">|</span>
            <span className="text-slate-500">
              Profit <strong className="text-[#059669]">{formatINR(summary.profit)}</strong>
            </span>
          </div>
        }
      />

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
        {filteredTransactions.length === 0 ? (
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
                <TableHead className="text-right">Profit</TableHead>
                <TableHead className="text-right">Receipt</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {filteredTransactions.map((txn) => {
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

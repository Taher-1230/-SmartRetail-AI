import { Printer } from 'lucide-react'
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
import type { StoreSettings, Transaction } from '@/types'
import { formatIndianDateTime, formatINR } from '@/utils/formatters'

interface PrintableReceiptModalProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  transaction: Transaction | null
  settings: StoreSettings
}

export function PrintableReceiptModal({
  open,
  onOpenChange,
  transaction,
  settings,
}: PrintableReceiptModalProps) {
  if (!transaction) return null

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-md print:border-0 print:shadow-none">
        <DialogHeader className="no-print">
          <div className="flex items-center gap-2">
            <DialogTitle>Tax Invoice Receipt</DialogTitle>
            <Badge variant="default">Simulated Payment</Badge>
          </div>
          <DialogDescription>
            Invoice {transaction.invoiceNumber} recorded and inventory updated.
          </DialogDescription>
        </DialogHeader>

        {/* Printable Receipt Body */}
        <div className="rounded-md border border-slate-200 bg-white p-4 text-xs text-slate-800 print:border-0 print:p-0">
          <div className="border-b border-dashed border-slate-300 pb-3 text-center">
            <p className="text-sm font-bold text-slate-900">{settings.storeName}</p>
            <p className="text-[11px] text-slate-600">{settings.address}</p>
            <p className="text-[11px] text-slate-600">{settings.city}</p>
            <p className="mt-0.5 text-[11px] text-slate-500">
              GSTIN: {settings.gstin} · Tel: {settings.phone}
            </p>
          </div>

          <div className="mt-3 space-y-1 border-b border-dashed border-slate-300 pb-3">
            <div className="flex justify-between">
              <span className="text-slate-500">Invoice No:</span>
              <span className="font-mono font-semibold text-slate-900">
                {transaction.invoiceNumber}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Date & Time:</span>
              <span>{formatIndianDateTime(transaction.createdAt)}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Customer:</span>
              <span>{transaction.customerName}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Payment Mode:</span>
              <span className="font-medium">{transaction.paymentMethod} (Simulated)</span>
            </div>
          </div>

          <table className="mt-3 w-full text-left">
            <thead>
              <tr className="border-b border-slate-200 text-[11px] text-slate-500">
                <th className="pb-1.5 font-medium">Item</th>
                <th className="pb-1.5 text-center font-medium">Qty</th>
                <th className="pb-1.5 text-right font-medium">Amount</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {transaction.items.map((item) => (
                <tr key={item.productId}>
                  <td className="py-1.5 pr-2">
                    <p className="font-medium text-slate-900">{item.productName}</p>
                    <p className="text-[10px] text-slate-500">
                      {formatINR(item.unitPrice)} × {item.quantity}
                      {item.discountAmount > 0 ? ` (-${formatINR(item.discountAmount)})` : ''}
                    </p>
                  </td>
                  <td className="py-1.5 text-center">{item.quantity}</td>
                  <td className="py-1.5 text-right font-medium text-slate-900">
                    {formatINR(item.lineTotal)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>

          <div className="mt-3 space-y-1 border-t border-dashed border-slate-300 pt-3">
            <div className="flex justify-between text-slate-600">
              <span>Subtotal</span>
              <span>{formatINR(transaction.subtotal)}</span>
            </div>
            {transaction.discountTotal > 0 && (
              <div className="flex justify-between text-emerald-700">
                <span>Discount</span>
                <span>-{formatINR(transaction.discountTotal)}</span>
              </div>
            )}
            <div className="flex justify-between text-slate-600">
              <span>GST ({settings.gstRatePercent}%)</span>
              <span>{formatINR(transaction.taxAmount)}</span>
            </div>
            <div className="flex justify-between border-t border-slate-200 pt-1.5 text-sm font-bold text-slate-900">
              <span>Grand Total</span>
              <span>{formatINR(transaction.totalAmount)}</span>
            </div>
          </div>

          <p className="mt-4 text-center text-[10px] text-slate-400">
            Thank you for shopping at {settings.storeName}. Demo receipt — no real payment processed.
          </p>
        </div>

        <DialogFooter className="no-print">
          <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
            Close
          </Button>
          <Button type="button" onClick={() => window.print()}>
            <Printer className="h-4 w-4" />
            Print Receipt
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

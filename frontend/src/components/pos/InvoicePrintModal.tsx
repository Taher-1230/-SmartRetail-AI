import { useState } from 'react'
import { Download, Printer } from 'lucide-react'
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
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { useToast } from '@/hooks/useToast'
import { desktopBridge } from '@/runtime/desktopBridge'
import type { PrinterFormat, StoreSettings, Transaction } from '@/types'
import { formatIndianDateTime, formatINR } from '@/utils/formatters'

interface InvoicePrintModalProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  transaction: Transaction | null
  settings: StoreSettings
}

export function InvoicePrintModal({
  open,
  onOpenChange,
  transaction,
  settings,
}: InvoicePrintModalProps) {
  const { showToast } = useToast()
  const [selectedFormat, setSelectedFormat] = useState<PrinterFormat | null>(null)
  const [busyAction, setBusyAction] = useState<'print' | 'pdf' | null>(null)
  const format = selectedFormat ?? settings.defaultPrinterFormat ?? '80MM'

  if (!transaction) return null

  const isLegacy = transaction.billType === 'LEGACY_DEMO'
  const isTaxInvoice = transaction.billType === 'TAX_INVOICE'

  const storeTitle = isLegacy
    ? 'Historical Demo Record'
    : (transaction.storeNameSnapshot ?? settings.storeName)
  const storeAddress = isLegacy
    ? ''
    : [transaction.storeAddressSnapshot, transaction.storeCitySnapshot]
        .filter(Boolean)
        .join(', ')
  const storePhone = isLegacy ? '' : (transaction.storePhoneSnapshot ?? '')
  const storeEmail = isLegacy ? '' : (transaction.storeEmailSnapshot ?? '')
  const storeGstin = isLegacy ? '' : (transaction.storeGstinSnapshot ?? '')
  const storeLogo = isLegacy ? null : (transaction.storeLogoSnapshot ?? null)
  const footerText = isLegacy ? '' : (transaction.invoiceFooterSnapshot ?? '')
  const policyText = isLegacy ? '' : (transaction.returnPolicySnapshot ?? '')

  const buildDesktopPayload = () => ({
    kind: 'invoice' as const,
    format,
    invoiceNumber: transaction.invoiceNumber,
    createdAt: formatIndianDateTime(transaction.createdAt),
    billType: transaction.billType,
    storeName: storeTitle,
    storeAddress,
    storePhone,
    storeGstin,
    customerName: transaction.customerName,
    customerPhone: transaction.customerPhone ?? '',
    paymentMethod: transaction.paymentMethod === 'BankTransfer' ? 'Bank transfer' : transaction.paymentMethod,
    balanceDue: transaction.settlement?.outstanding == null ? undefined : Number(transaction.settlement.outstanding),
    advanceApplied: transaction.advanceApplied == null ? undefined : Number(transaction.advanceApplied),
    paymentDueDate: transaction.settlement?.dueDate || undefined,
    tenderDetails: transaction.initialPayments?.map((tender) => ({
      method: tender.method === 'BankTransfer' ? 'Bank transfer' : tender.method, amount: Number(tender.amount),
    })),
    customerAddress: transaction.customerAddressSnapshot || undefined,
    customerGstin: transaction.customerGstinSnapshot || undefined,
    subtotal: transaction.subtotal,
    discountTotal: transaction.discountTotal,
    taxAmount: transaction.taxAmount,
    cgstAmount: transaction.cgstAmount ?? 0,
    sgstAmount: transaction.sgstAmount ?? 0,
    igstAmount: transaction.igstAmount ?? 0,
    totalAmount: transaction.totalAmount,
    footerText,
    returnPolicy: policyText,
    items: transaction.items.map((item) => ({
      name: item.productName,
      sku: item.sku,
      hsnCode: item.hsnCode ?? null,
      quantity: item.quantity,
      unitPrice: item.unitPrice,
      taxRate: item.taxRate ?? null,
      lineTotal: item.lineTotal,
    })),
  })

  const handleDownloadPdf = async () => {
    setBusyAction('pdf')
    try {
      if (!desktopBridge.isDesktop()) {
        const { generateInvoicePdf } = await import('@/utils/pdfInvoice')
        generateInvoicePdf(transaction, settings, format)
        return
      }
      const res = await desktopBridge.saveDocumentPdf(
        buildDesktopPayload(),
        `${transaction.invoiceNumber}_${format}.pdf`,
      )
      if (res?.status === 'saved') {
        showToast({ variant: 'success', title: 'PDF saved', description: res.filePath ?? 'Saved.' })
      } else if (res?.status === 'failed') {
        showToast({ variant: 'error', title: 'PDF export failed', description: res.message })
      }
    } catch (error) {
      showToast({ variant: 'error', title: 'PDF export failed', description: error instanceof Error ? error.message : undefined })
    } finally {
      setBusyAction(null)
    }
  }

  const handlePrint = async () => {
    if (!desktopBridge.isDesktop()) {
      window.print()
      return
    }
    setBusyAction('print')
    try {
      const info = await desktopBridge.getRuntimeInfo()
      const res = await desktopBridge.printDocument(buildDesktopPayload(), {
        deviceName: info?.preferences.defaultReceiptPrinter ?? null,
        silent: false,
      })
      if (res?.status === 'submitted') {
        showToast({
          variant: 'success',
          title: 'Print job submitted',
          description: res.message,
        })
      } else if (res?.status === 'failed') {
        showToast({ variant: 'error', title: 'Print failed', description: res.message })
      }
    } finally {
      setBusyAction(null)
    }
  }

  const containerWidthClass =
    format === 'A4'
      ? 'max-w-2xl print:w-[190mm] print:max-w-none'
      : format === '80MM'
        ? 'max-w-sm print:w-[74mm] print:max-w-none print:text-[11px]'
        : 'max-w-[260px] mx-auto print:w-[52mm] print:max-w-none print:text-[10px]'

  return (
    <Dialog
      open={open}
      onOpenChange={(nextOpen) => {
        if (!nextOpen) setSelectedFormat(null)
        onOpenChange(nextOpen)
      }}
    >
      <DialogContent className="max-w-3xl max-h-[92vh] overflow-y-auto print:border-0 print:p-0 print:shadow-none">
        <DialogHeader className="no-print">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <DialogTitle>
                {isTaxInvoice
                  ? 'Tax Invoice'
                  : isLegacy
                    ? 'Legacy Demo Receipt'
                    : 'Retail Bill'}
              </DialogTitle>
              <Badge variant={isLegacy ? 'secondary' : 'default'}>
                {isLegacy ? 'Legacy Demo' : 'Recorded'}
              </Badge>
            </div>
            <div className="w-44">
              <Select value={format} onValueChange={(v) => setSelectedFormat(v as PrinterFormat)}>
                <SelectTrigger aria-label="Select invoice print format">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="A4">A4 Tax Invoice / Bill</SelectItem>
                  <SelectItem value="80MM">80 mm Thermal Roll</SelectItem>
                  <SelectItem value="58MM">58 mm Thermal Roll</SelectItem>
                </SelectContent>
              </Select>
            </div>
          </div>
          <DialogDescription>
            Invoice {transaction.invoiceNumber} · Immutable snapshot rendered cleanly without altering historical totals.
          </DialogDescription>
        </DialogHeader>

        {/* Printable Body */}
        <div
          className={`mx-auto w-full rounded-md border border-slate-200 bg-white p-4 text-xs text-slate-800 print:border-0 print:p-0 ${containerWidthClass}`}
        >
          <div className="border-b border-dashed border-slate-300 pb-3 text-center">
            {storeLogo && (
              <img
                src={storeLogo}
                alt={storeTitle}
                className="mx-auto mb-2 h-10 max-w-[140px] object-contain"
              />
            )}
            <p className="text-sm font-bold text-slate-900">{storeTitle}</p>
            {isLegacy ? (
              <p className="mt-1 text-[11px] text-amber-700">
                Seeded Day 1–2 historical record — store header details were not configured at time of sale.
              </p>
            ) : (
              <>
                {storeAddress && <p className="text-[11px] text-slate-600">{storeAddress}</p>}
                {(storePhone || storeEmail) && (
                  <p className="text-[11px] text-slate-500">
                    {[storePhone ? `Tel: ${storePhone}` : '', storeEmail]
                      .filter(Boolean)
                      .join(' · ')}
                  </p>
                )}
                {isTaxInvoice && storeGstin ? (
                  <p className="mt-0.5 text-[11px] font-semibold text-slate-700">
                    GSTIN: {storeGstin}
                  </p>
                ) : (
                  <p className="mt-0.5 text-[10px] uppercase tracking-wide text-slate-500">
                    Ordinary Retail Bill (Unregistered for GST)
                  </p>
                )}
              </>
            )}
          </div>

          <div className="mt-3 space-y-1 border-b border-dashed border-slate-300 pb-3">
            <div className="flex justify-between gap-2">
              <span className="text-slate-500">Invoice No:</span>
              <span className="font-mono font-semibold text-slate-900">
                {transaction.invoiceNumber}
              </span>
            </div>
            <div className="flex justify-between gap-2">
              <span className="text-slate-500">Date & Time:</span>
              <span>{formatIndianDateTime(transaction.createdAt)}</span>
            </div>
            <div className="flex justify-between gap-2">
              <span className="text-slate-500">Customer:</span>
              <span>{transaction.customerName}</span>
            </div>
            {transaction.customerPhone && (
              <div className="flex justify-between gap-2">
                <span className="text-slate-500">Phone:</span>
                <span>{transaction.customerPhone}</span>
              </div>
            )}
            <div className="flex justify-between gap-2">
              <span className="text-slate-500">Payment Mode:</span>
              <span className="font-medium">{transaction.paymentMethod === 'BankTransfer' ? 'Bank transfer' : transaction.paymentMethod}</span>
            </div>
          </div>

          <table className="mt-3 w-full text-left">
            <thead>
              <tr className="border-b border-slate-200 text-[11px] text-slate-500">
                <th className="pb-1.5 font-medium">Item</th>
                <th className="pb-1.5 text-center font-medium">Qty</th>
                {format === 'A4' && <th className="pb-1.5 text-right font-medium">Rate</th>}
                {format === 'A4' && <th className="pb-1.5 text-right font-medium">Tax</th>}
                <th className="pb-1.5 text-right font-medium">Amount</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {transaction.items.map((item) => (
                <tr key={item.id ?? item.productId} className="break-inside-avoid">
                  <td className="py-1.5 pr-2">
                    <p className="font-medium text-slate-900">{item.productName}</p>
                    <p className="text-[10px] text-slate-500">
                      {item.sku}
                      {item.hsnCode ? ` · HSN ${item.hsnCode}` : ''}
                      {format !== 'A4' ? ` · ${formatINR(item.unitPrice, true)} × ${item.quantity}` : ''}
                      {item.discountAmount > 0 ? ` (-${formatINR(item.discountAmount, true)})` : ''}
                    </p>
                  </td>
                  <td className="py-1.5 text-center">{item.quantity}</td>
                  {format === 'A4' && (
                    <td className="tabular-nums py-1.5 text-right">{formatINR(item.unitPrice, true)}</td>
                  )}
                  {format === 'A4' && (
                    <td className="tabular-nums py-1.5 text-right text-slate-600">
                      {formatINR(item.taxAmount ?? 0, true)}
                    </td>
                  )}
                  <td className="tabular-nums py-1.5 text-right font-medium text-slate-900">
                    {formatINR(item.lineTotal, true)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>

          <div className="mt-3 space-y-1 border-t border-dashed border-slate-300 pt-3">
            <div className="flex justify-between text-slate-600">
              <span>Subtotal</span>
              <span className="tabular-nums">{formatINR(transaction.subtotal, true)}</span>
            </div>
            {transaction.discountTotal > 0 && (
              <div className="flex justify-between text-emerald-700">
                <span>Discount</span>
                <span className="tabular-nums">-{formatINR(transaction.discountTotal, true)}</span>
              </div>
            )}
            {transaction.taxAmount > 0 && (
              <>
                {(transaction.igstAmount ?? 0) > 0 ? (
                  <div className="flex justify-between text-slate-600">
                    <span>IGST</span>
                    <span className="tabular-nums">{formatINR(transaction.igstAmount ?? 0, true)}</span>
                  </div>
                ) : (transaction.cgstAmount ?? 0) > 0 || (transaction.sgstAmount ?? 0) > 0 ? (
                  <>
                    <div className="flex justify-between text-slate-600">
                      <span>CGST</span>
                      <span className="tabular-nums">{formatINR(transaction.cgstAmount ?? 0, true)}</span>
                    </div>
                    <div className="flex justify-between text-slate-600">
                      <span>SGST</span>
                      <span className="tabular-nums">{formatINR(transaction.sgstAmount ?? 0, true)}</span>
                    </div>
                  </>
                ) : (
                  <div className="flex justify-between text-slate-600">
                    <span>Tax / GST</span>
                    <span className="tabular-nums">{formatINR(transaction.taxAmount, true)}</span>
                  </div>
                )}
              </>
            )}
            <div className="flex justify-between border-t border-slate-200 pt-1.5 text-sm font-bold text-slate-900">
              <span>Grand Total</span>
              <span className="tabular-nums">{formatINR(transaction.totalAmount, true)}</span>
            </div>
            {transaction.initialPayments?.map((tender) => <div key={tender.method} className="flex justify-between">
              <span>{tender.method === 'BankTransfer' ? 'Bank transfer' : tender.method}</span>
              <span>{formatINR(Number(tender.amount), true)}</span>
            </div>)}
            {Number(transaction.advanceApplied) > 0 && <div className="flex justify-between"><span>Advance applied</span><span>{formatINR(Number(transaction.advanceApplied), true)}</span></div>}
            {transaction.settlement?.outstanding != null && (
              <div className="flex justify-between">
                <span>Outstanding</span>
                <span className="font-semibold">{formatINR(Number(transaction.settlement.outstanding), true)}</span>
              </div>
            )}
            {transaction.settlement?.dueDate && <p>Due {transaction.settlement.dueDate}</p>}
            {transaction.paymentMethod === 'Cash' &&
              transaction.cashReceived !== null &&
              transaction.cashReceived !== undefined && (
                <div className="space-y-0.5 pt-1 text-[11px] text-slate-600">
                  <div className="flex justify-between">
                    <span>Cash Tendered</span>
                    <span className="tabular-nums">{formatINR(transaction.cashReceived, true)}</span>
                  </div>
                  <div className="flex justify-between font-medium text-slate-800">
                    <span>Change Returned</span>
                    <span className="tabular-nums">
                      {formatINR(transaction.changeReturned ?? 0, true)}
                    </span>
                  </div>
                </div>
              )}
          </div>

          {(footerText || policyText) && (
            <div className="mt-4 space-y-1 border-t border-dashed border-slate-200 pt-3 text-center text-[10px] text-slate-500">
              {footerText && <p className="font-medium text-slate-700">{footerText}</p>}
              {policyText && <p>Return Policy: {policyText}</p>}
            </div>
          )}
        </div>

        <DialogFooter className="no-print flex-wrap gap-2">
          <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
            Close
          </Button>
          <Button
            type="button"
            variant="secondary"
            disabled={busyAction !== null}
            onClick={() => void handleDownloadPdf()}
          >
            <Download className="h-4 w-4" />
            Download PDF ({format})
          </Button>
          <Button type="button" disabled={busyAction !== null} onClick={() => void handlePrint()}>
            <Printer className="h-4 w-4" />
            Print ({format})
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

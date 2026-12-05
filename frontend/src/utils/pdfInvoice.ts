import { jsPDF } from 'jspdf'
import type { PrinterFormat, StoreSettings, Transaction } from '@/types'
import { formatIndianDateTime } from '@/utils/formatters'

/**
 * Standard PDF Type1 Helvetica lacks the U+20B9 Rupee glyph; use explicit ASCII-safe "Rs."
 * formatting inside downloaded PDFs so amounts never render corrupted glyphs across viewers.
 */
export function formatPdfMoney(value: number): string {
  const formatted = new Intl.NumberFormat('en-IN', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(value)
  return `Rs. ${formatted}`
}

export function buildInvoicePdf(
  txn: Transaction,
  settings: StoreSettings,
  format: PrinterFormat,
): jsPDF {
  const isLegacy = txn.billType === 'LEGACY_DEMO'
  const pageWidthMm = format === 'A4' ? 210 : format === '80MM' ? 80 : 58
  const pageHeightMm = format === 'A4' ? 297 : 220
  const margin = format === 'A4' ? 14 : 4
  const contentWidth = pageWidthMm - margin * 2

  const doc = new jsPDF({
    orientation: 'portrait',
    unit: 'mm',
    format: format === 'A4' ? 'a4' : [pageWidthMm, pageHeightMm],
  })

  let y = format === 'A4' ? 16 : 8

  const ensureSpace = (neededMm: number) => {
    const limit = pageHeightMm - (format === 'A4' ? 14 : 10)
    if (y + neededMm > limit) {
      doc.addPage(format === 'A4' ? 'a4' : [pageWidthMm, pageHeightMm])
      y = format === 'A4' ? 16 : 8
    }
  }

  const storeTitle = isLegacy
    ? 'Historical Demo Transaction'
    : (txn.storeNameSnapshot ?? settings.storeName)
  const storeAddress = isLegacy
    ? ''
    : [txn.storeAddressSnapshot, txn.storeCitySnapshot].filter(Boolean).join(', ')
  const storePhone = isLegacy ? '' : (txn.storePhoneSnapshot ?? '')
  const storeGstin = isLegacy ? '' : (txn.storeGstinSnapshot ?? '')
  const footerText = isLegacy ? '' : (txn.invoiceFooterSnapshot ?? '')
  const policyText = isLegacy ? '' : (txn.returnPolicySnapshot ?? '')

  // Header
  doc.setFont('helvetica', 'bold')
  doc.setFontSize(format === 'A4' ? 15 : 10)
  const titleLines = doc.splitTextToSize(storeTitle, contentWidth) as string[]
  doc.text(titleLines, pageWidthMm / 2, y, { align: 'center' })
  y += titleLines.length * (format === 'A4' ? 6 : 4.5)

  doc.setFont('helvetica', 'normal')
  doc.setFontSize(format === 'A4' ? 9 : 7)

  if (storeAddress) {
    const addrLines = doc.splitTextToSize(storeAddress, contentWidth)
    doc.text(addrLines, pageWidthMm / 2, y, { align: 'center' })
    y += addrLines.length * (format === 'A4' ? 4 : 3)
  }
  if (storePhone) {
    doc.text(`Tel: ${storePhone}`, pageWidthMm / 2, y, { align: 'center' })
    y += format === 'A4' ? 4 : 3
  }
  if (storeGstin) {
    doc.text(`GSTIN: ${storeGstin}`, pageWidthMm / 2, y, { align: 'center' })
    y += format === 'A4' ? 4 : 3
  }

  const docTypeLabel =
    txn.billType === 'TAX_INVOICE'
      ? 'TAX INVOICE'
      : txn.billType === 'LEGACY_DEMO'
        ? 'LEGACY DEMO RECORD'
        : 'RETAIL BILL (NON-GST)'

  doc.setFont('helvetica', 'bold')
  doc.text(docTypeLabel, pageWidthMm / 2, y + 1, { align: 'center' })
  y += format === 'A4' ? 6 : 4.5

  doc.setDrawColor(180)
  doc.line(margin, y, pageWidthMm - margin, y)
  y += 4

  // Metadata
  doc.setFont('helvetica', 'normal')
  doc.setFontSize(format === 'A4' ? 9 : 7)
  const metaRows: Array<[string, string]> = [
    ['Invoice No', txn.invoiceNumber],
    ['Date & Time', formatIndianDateTime(txn.createdAt)],
    ['Customer', txn.customerName],
  ]
  if (txn.customerPhone) {
    metaRows.push(['Phone', txn.customerPhone])
  }
  metaRows.push(['Payment', txn.paymentMethod === 'BankTransfer' ? 'Bank transfer' : txn.paymentMethod])
  for (const tender of txn.initialPayments ?? []) {
    metaRows.push([tender.method === 'BankTransfer' ? 'Bank transfer' : tender.method, formatPdfMoney(Number(tender.amount))])
  }
  if (txn.customerAddressSnapshot) metaRows.push(['Address', txn.customerAddressSnapshot])
  if (txn.customerGstinSnapshot) metaRows.push(['GSTIN', txn.customerGstinSnapshot])
  if (Number(txn.advanceApplied) > 0) metaRows.push(['Advance applied', formatPdfMoney(Number(txn.advanceApplied))])
  if (txn.settlement?.status !== 'HISTORICAL' && txn.settlement?.outstanding != null) {
    metaRows.push(['Outstanding', formatPdfMoney(Number(txn.settlement.outstanding))])
    if (txn.settlement.dueDate) metaRows.push(['Due date', txn.settlement.dueDate])
  }

  for (const [k, v] of metaRows) {
    const lineHeight = format === 'A4' ? 4.5 : 3.4
    const valueWidth = contentWidth - doc.getTextWidth(k + ':') - 2
    const wrapped = doc.splitTextToSize(v, valueWidth) as string[]
    ensureSpace(lineHeight * wrapped.length)
    doc.text(`${k}:`, margin, y)
    doc.text(wrapped, pageWidthMm - margin, y, { align: 'right' })
    y += lineHeight * wrapped.length
  }

  y += 1.5
  doc.line(margin, y, pageWidthMm - margin, y)
  y += 4

  // Line items header
  doc.setFont('helvetica', 'bold')
  doc.setFontSize(format === 'A4' ? 8.5 : 6.8)
  if (format === 'A4') {
    doc.text('Item / SKU / HSN', margin, y)
    doc.text('Qty', margin + 102, y, { align: 'right' })
    doc.text('Rate', margin + 128, y, { align: 'right' })
    doc.text('Tax', margin + 152, y, { align: 'right' })
    doc.text('Total', pageWidthMm - margin, y, { align: 'right' })
  } else {
    doc.text('Item', margin, y)
    doc.text('Qty', pageWidthMm - margin - 22, y, { align: 'right' })
    doc.text('Total', pageWidthMm - margin, y, { align: 'right' })
  }
  y += 3.5
  doc.line(margin, y, pageWidthMm - margin, y)
  y += 4

  // Line items with multi-page overflow protection
  doc.setFont('helvetica', 'normal')
  const nameColWidth = format === 'A4' ? 88 : contentWidth - 26
  for (const item of txn.items) {
    const label = `${item.productName} (${item.sku}${item.hsnCode ? ` | HSN ${item.hsnCode}` : ''})`
    const wrappedName = doc.splitTextToSize(label, nameColWidth) as string[]
    const rowHeight = Math.max(wrappedName.length * (format === 'A4' ? 4.2 : 3.2), 4.5) + 1.5
    ensureSpace(rowHeight + 4)

    doc.text(wrappedName, margin, y)
    if (format === 'A4') {
      doc.text(String(item.quantity), margin + 102, y, { align: 'right' })
      doc.text(formatPdfMoney(Number(item.unitPrice)), margin + 128, y, { align: 'right' })
      doc.text(formatPdfMoney(Number(item.taxAmount ?? 0)), margin + 152, y, { align: 'right' })
      doc.text(formatPdfMoney(Number(item.lineTotal)), pageWidthMm - margin, y, { align: 'right' })
    } else {
      doc.text(String(item.quantity), pageWidthMm - margin - 22, y, { align: 'right' })
      doc.text(formatPdfMoney(Number(item.lineTotal)), pageWidthMm - margin, y, { align: 'right' })
    }
    y += rowHeight
  }

  ensureSpace(38)
  doc.line(margin, y, pageWidthMm - margin, y)
  y += 4

  // Totals
  doc.setFontSize(format === 'A4' ? 9 : 7.2)
  const subtotalNum = Number(txn.subtotal)
  const discountNum = Number(txn.discountTotal)
  const taxNum = Number(txn.taxAmount)
  const igstNum = Number(txn.igstAmount ?? 0)
  const cgstNum = Number(txn.cgstAmount ?? 0)
  const sgstNum = Number(txn.sgstAmount ?? 0)
  const totalNum = Number(txn.totalAmount)

  const summaryRows: Array<[string, string]> = [['Subtotal', formatPdfMoney(subtotalNum)]]
  if (discountNum > 0) {
    summaryRows.push(['Discount', `-${formatPdfMoney(discountNum)}`])
  }
  if (taxNum > 0) {
    if (igstNum > 0) {
      summaryRows.push(['IGST', formatPdfMoney(igstNum)])
    } else if (cgstNum > 0 || sgstNum > 0) {
      summaryRows.push(['CGST', formatPdfMoney(cgstNum)])
      summaryRows.push(['SGST', formatPdfMoney(sgstNum)])
    } else {
      summaryRows.push(['Tax / GST', formatPdfMoney(taxNum)])
    }
  }

  for (const [label, val] of summaryRows) {
    doc.text(label, margin, y)
    doc.text(val, pageWidthMm - margin, y, { align: 'right' })
    y += format === 'A4' ? 4.5 : 3.5
  }

  doc.setFont('helvetica', 'bold')
  doc.setFontSize(format === 'A4' ? 11 : 8.5)
  doc.text('Grand Total', margin, y + 1)
  doc.text(formatPdfMoney(totalNum), pageWidthMm - margin, y + 1, { align: 'right' })
  y += format === 'A4' ? 6 : 5

  doc.setFont('helvetica', 'normal')
  doc.setFontSize(format === 'A4' ? 8.5 : 6.8)
  if (txn.paymentMethod === 'Cash' && txn.cashReceived !== null && txn.cashReceived !== undefined) {
    doc.text('Cash Tendered', margin, y)
    doc.text(formatPdfMoney(Number(txn.cashReceived)), pageWidthMm - margin, y, { align: 'right' })
    y += 3.8
    doc.text('Change Returned', margin, y)
    doc.text(formatPdfMoney(Number(txn.changeReturned ?? 0)), pageWidthMm - margin, y, { align: 'right' })
    y += 4.2
  }

  if (footerText) {
    ensureSpace(12)
    const fLines = doc.splitTextToSize(footerText, contentWidth)
    doc.text(fLines, pageWidthMm / 2, y + 2, { align: 'center' })
    y += fLines.length * 3.5 + 2
  }
  if (policyText) {
    ensureSpace(12)
    doc.setFontSize(format === 'A4' ? 7.5 : 6.2)
    const pLines = doc.splitTextToSize(`Return Policy: ${policyText}`, contentWidth)
    doc.text(pLines, pageWidthMm / 2, y + 1, { align: 'center' })
  }

  return doc
}

export function generateInvoicePdf(
  txn: Transaction,
  settings: StoreSettings,
  format: PrinterFormat,
): void {
  const doc = buildInvoicePdf(txn, settings, format)
  doc.save(`${txn.invoiceNumber}_${format}.pdf`)
}

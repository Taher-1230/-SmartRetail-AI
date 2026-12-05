import type { PrinterFormat, StoreSettings, Transaction } from '@/types'
import { formatIndianDateTime } from '@/utils/formatters'

const DECIMAL_TEXT_RE = /^-?\d+(?:\.\d+)?$/

export function toDocumentNumber(value: unknown, fieldName: string): number {
  if (typeof value === 'number') {
    if (!Number.isFinite(value)) {
      throw new Error(`Invalid numeric value for ${fieldName}.`)
    }
    return value
  }
  if (typeof value === 'string') {
    const trimmed = value.trim()
    if (DECIMAL_TEXT_RE.test(trimmed)) {
      const parsed = Number(trimmed)
      if (Number.isFinite(parsed)) return parsed
    }
  }
  throw new Error(`Invalid numeric value for ${fieldName}.`)
}

export function toOptionalDocumentNumber(value: unknown, fieldName: string): number | undefined {
  if (value === undefined || value === null || value === '') return undefined
  return toDocumentNumber(value, fieldName)
}

export function buildInvoiceDesktopPayload(
  transaction: Transaction,
  settings: StoreSettings,
  format: PrinterFormat,
) {
  const isLegacy = transaction.billType === 'LEGACY_DEMO'
  const storeTitle = isLegacy
    ? 'Historical Demo Record'
    : (transaction.storeNameSnapshot ?? settings.storeName)
  const storeAddress = isLegacy
    ? ''
    : [transaction.storeAddressSnapshot, transaction.storeCitySnapshot]
        .filter(Boolean)
        .join(', ')
  const storePhone = isLegacy ? '' : (transaction.storePhoneSnapshot ?? '')
  const storeGstin = isLegacy ? '' : (transaction.storeGstinSnapshot ?? '')
  const footerText = isLegacy ? '' : (transaction.invoiceFooterSnapshot ?? '')
  const policyText = isLegacy ? '' : (transaction.returnPolicySnapshot ?? '')

  return {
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
    balanceDue: toOptionalDocumentNumber(transaction.settlement?.outstanding, 'settlement.outstanding'),
    advanceApplied: toOptionalDocumentNumber(transaction.advanceApplied, 'advanceApplied'),
    paymentDueDate: transaction.settlement?.dueDate || undefined,
    tenderDetails: transaction.initialPayments?.map((tender, idx) => ({
      method: tender.method === 'BankTransfer' ? 'Bank transfer' : tender.method,
      amount: toDocumentNumber(tender.amount, `initialPayments[${idx}].amount`),
    })),
    customerAddress: transaction.customerAddressSnapshot || undefined,
    customerGstin: transaction.customerGstinSnapshot || undefined,
    subtotal: toDocumentNumber(transaction.subtotal, 'subtotal'),
    discountTotal: toDocumentNumber(transaction.discountTotal, 'discountTotal'),
    taxAmount: toDocumentNumber(transaction.taxAmount, 'taxAmount'),
    cgstAmount: toOptionalDocumentNumber(transaction.cgstAmount, 'cgstAmount') ?? 0,
    sgstAmount: toOptionalDocumentNumber(transaction.sgstAmount, 'sgstAmount') ?? 0,
    igstAmount: toOptionalDocumentNumber(transaction.igstAmount, 'igstAmount') ?? 0,
    totalAmount: toDocumentNumber(transaction.totalAmount, 'totalAmount'),
    footerText,
    returnPolicy: policyText,
    items: transaction.items.map((item, idx) => ({
      name: item.productName,
      sku: item.sku,
      hsnCode: item.hsnCode ?? null,
      quantity: Math.trunc(toDocumentNumber(item.quantity, `items[${idx}].quantity`)),
      unitPrice: toDocumentNumber(item.unitPrice, `items[${idx}].unitPrice`),
      taxRate:
        item.taxRate === undefined || item.taxRate === null
          ? null
          : toDocumentNumber(item.taxRate, `items[${idx}].taxRate`),
      lineTotal: toDocumentNumber(item.lineTotal, `items[${idx}].lineTotal`),
    })),
  }
}

import type { DateRangePreset, Product, StockStatus, Transaction } from '@/types'

/**
 * Derives stock status consistently from quantity and reorder threshold.
 */
export function getStockStatus(product: Pick<Product, 'stockQuantity' | 'reorderThreshold'>): StockStatus {
  if (product.stockQuantity <= 0) return 'out_of_stock'
  if (product.stockQuantity <= product.reorderThreshold) return 'low_stock'
  return 'in_stock'
}

/**
 * Computes gross margin percentage for a product.
 */
export function getMarginPercent(purchasePrice: number, sellingPrice: number): number {
  if (sellingPrice <= 0) return 0
  return Math.round(((sellingPrice - purchasePrice) / sellingPrice) * 100)
}

/**
 * Filters transactions according to the active date range preset anchored to the latest date in data or today.
 */
export function filterTransactionsByRange(
  transactions: Transaction[],
  range: DateRangePreset,
  referenceNow = new Date(),
): Transaction[] {
  if (range === 'all') return transactions

  const days = range === '7d' ? 7 : range === '30d' ? 30 : 90
  const cutoff = new Date(referenceNow)
  cutoff.setHours(0, 0, 0, 0)
  cutoff.setDate(cutoff.getDate() - (days - 1))

  return transactions.filter((txn) => new Date(txn.createdAt).getTime() >= cutoff.getTime())
}

/**
 * Generates a unique invoice number using date and sequential counter.
 */
export function generateInvoiceNumber(existingCount: number, date = new Date()): string {
  const yyyy = date.getFullYear()
  const mm = String(date.getMonth() + 1).padStart(2, '0')
  const dd = String(date.getDate()).padStart(2, '0')
  const seq = String(existingCount + 1).padStart(4, '0')
  return `INV-${yyyy}${mm}${dd}-${seq}`
}

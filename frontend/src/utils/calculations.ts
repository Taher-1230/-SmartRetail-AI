import type { DateRangePreset, Product, StockStatus, Transaction } from '@/types'

/**
 * Derives stock status consistently from quantity and reorder threshold.
 */
export function getStockStatus(
  product: Pick<Product, 'stockQuantity' | 'reorderThreshold'>,
): StockStatus {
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
 * Filters transactions according to the active date range preset.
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

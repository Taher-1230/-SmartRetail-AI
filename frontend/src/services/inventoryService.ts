import type { Product, StockAdjustment } from '@/types'
import { getStockStatus } from '@/utils/calculations'

export interface InventorySummary {
  totalUnits: number
  costValue: number
  retailValue: number
  lowStockCount: number
  outOfStockCount: number
  healthyStockCount: number
}

export interface AdjustmentResult {
  products: Product[]
  adjustment?: StockAdjustment
  error?: string
}

/**
 * Inventory valuation & stock adjustment service.
 * Day 2 FastAPI targets:
 * - GET /api/v1/inventory/summary
 * - POST /api/v1/inventory/adjustments
 */
export const inventoryService = {
  getSummary(products: Product[]): InventorySummary {
    return products.reduce<InventorySummary>(
      (acc, product) => {
        const status = getStockStatus(product)
        acc.totalUnits += product.stockQuantity
        acc.costValue += product.stockQuantity * product.purchasePrice
        acc.retailValue += product.stockQuantity * product.sellingPrice
        if (status === 'out_of_stock') acc.outOfStockCount += 1
        else if (status === 'low_stock') acc.lowStockCount += 1
        else acc.healthyStockCount += 1
        return acc
      },
      {
        totalUnits: 0,
        costValue: 0,
        retailValue: 0,
        lowStockCount: 0,
        outOfStockCount: 0,
        healthyStockCount: 0,
      },
    )
  },

  adjustStock(
    products: Product[],
    productId: string,
    quantityChange: number,
    reason: string,
    adjustedBy: string,
  ): AdjustmentResult {
    const target = products.find((p) => p.id === productId)
    if (!target) {
      return { products, error: 'Selected product was not found.' }
    }

    if (!Number.isInteger(quantityChange) || quantityChange === 0) {
      return { products, error: 'Quantity change must be a non-zero whole number.' }
    }

    const newQuantity = target.stockQuantity + quantityChange
    if (newQuantity < 0) {
      return {
        products,
        error: `Adjustment rejected: stock cannot become negative (available: ${target.stockQuantity}).`,
      }
    }

    const trimmedReason = reason.trim()
    if (!trimmedReason) {
      return { products, error: 'Please provide a reason for the stock adjustment.' }
    }

    const now = new Date().toISOString()
    const updatedProducts = products.map((p) =>
      p.id === productId ? { ...p, stockQuantity: newQuantity, updatedAt: now } : p,
    )

    const adjustment: StockAdjustment = {
      id: `adj-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
      productId: target.id,
      productName: target.name,
      sku: target.sku,
      previousQuantity: target.stockQuantity,
      quantityChange,
      newQuantity,
      reason: trimmedReason,
      adjustedBy,
      createdAt: now,
    }

    return { products: updatedProducts, adjustment }
  },
}

import type { Product, ProductInput } from '@/types'

export interface ProductServiceResult {
  products: Product[]
  product?: Product
  error?: string
}

function validateProductInput(input: ProductInput): string | null {
  if (!input.name.trim() || input.name.trim().length < 2) {
    return 'Product name must be at least 2 characters.'
  }
  if (!/^[A-Za-z0-9-]{3,}$/.test(input.sku.trim())) {
    return 'SKU must be at least 3 characters (letters, numbers, hyphens).'
  }
  if (!/^[0-9]{6,}$/.test(input.barcode.trim())) {
    return 'Barcode must contain at least 6 numeric digits.'
  }
  if (!Number.isFinite(input.purchasePrice) || input.purchasePrice <= 0) {
    return 'Purchase price must be greater than ₹0.'
  }
  if (!Number.isFinite(input.sellingPrice) || input.sellingPrice < input.purchasePrice) {
    return 'Selling price must be at least equal to purchase price.'
  }
  if (!Number.isInteger(input.stockQuantity) || input.stockQuantity < 0) {
    return 'Stock quantity must be a non-negative whole number.'
  }
  if (!Number.isInteger(input.reorderThreshold) || input.reorderThreshold < 0) {
    return 'Reorder threshold must be a non-negative whole number.'
  }
  return null
}

/**
 * Product catalog business logic.
 * Day 2 FastAPI targets:
 * - GET /api/v1/products
 * - POST /api/v1/products
 * - PATCH /api/v1/products/{id}
 * - DELETE /api/v1/products/{id}
 */
export const productService = {
  createProduct(existing: Product[], input: ProductInput): ProductServiceResult {
    const validationError = validateProductInput(input)
    if (validationError) {
      return { products: existing, error: validationError }
    }

    const skuExists = existing.some(
      (p) => p.sku.trim().toLowerCase() === input.sku.trim().toLowerCase(),
    )
    if (skuExists) {
      return { products: existing, error: `SKU "${input.sku}" already exists.` }
    }

    const barcodeExists = existing.some((p) => p.barcode.trim() === input.barcode.trim())
    if (barcodeExists) {
      return { products: existing, error: `Barcode "${input.barcode}" is already assigned.` }
    }

    const now = new Date().toISOString()
    const newProduct: Product = {
      ...input,
      name: input.name.trim(),
      sku: input.sku.trim(),
      barcode: input.barcode.trim(),
      brand: input.brand.trim(),
      colour: input.colour.trim(),
      size: input.size.trim(),
      id: `prod-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
      createdAt: now,
      updatedAt: now,
    }

    return {
      products: [newProduct, ...existing],
      product: newProduct,
    }
  },

  updateProduct(existing: Product[], id: string, input: ProductInput): ProductServiceResult {
    const validationError = validateProductInput(input)
    if (validationError) {
      return { products: existing, error: validationError }
    }

    const skuExists = existing.some(
      (p) => p.id !== id && p.sku.trim().toLowerCase() === input.sku.trim().toLowerCase(),
    )
    if (skuExists) {
      return { products: existing, error: `SKU "${input.sku}" belongs to another product.` }
    }

    const barcodeExists = existing.some(
      (p) => p.id !== id && p.barcode.trim() === input.barcode.trim(),
    )
    if (barcodeExists) {
      return {
        products: existing,
        error: `Barcode "${input.barcode}" belongs to another product.`,
      }
    }

    let updatedProduct: Product | undefined
    const products = existing.map((item) => {
      if (item.id !== id) return item
      updatedProduct = {
        ...item,
        ...input,
        name: input.name.trim(),
        sku: input.sku.trim(),
        barcode: input.barcode.trim(),
        brand: input.brand.trim(),
        colour: input.colour.trim(),
        size: input.size.trim(),
        updatedAt: new Date().toISOString(),
      }
      return updatedProduct
    })

    if (!updatedProduct) {
      return { products: existing, error: 'Product not found.' }
    }

    return { products, product: updatedProduct }
  },

  deleteProduct(existing: Product[], id: string): Product[] {
    return existing.filter((item) => item.id !== id)
  },

  findByBarcode(products: Product[], barcode: string): Product | undefined {
    const normalized = barcode.trim().toLowerCase()
    if (!normalized) return undefined
    return products.find(
      (p) => p.barcode.toLowerCase() === normalized || p.sku.toLowerCase() === normalized,
    )
  },
}

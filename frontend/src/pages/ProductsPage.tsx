import { useMemo, useState } from 'react'
import { Edit2, Package, Plus, Search, Trash2 } from 'lucide-react'
import { ProductFormDialog } from '@/components/products/ProductFormDialog'
import { ConfirmDialog } from '@/components/shared/ConfirmDialog'
import { EmptyState } from '@/components/shared/EmptyState'
import { PageHeader } from '@/components/shared/PageHeader'
import { StockStatusBadge } from '@/components/shared/StockStatusBadge'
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
import { useToast } from '@/hooks/useToast'
import { PRODUCT_CATEGORIES, type Product, type ProductInput } from '@/types'
import { getMarginPercent, getStockStatus } from '@/utils/calculations'
import { formatINR } from '@/utils/formatters'

export function ProductsPage() {
  const {
    products,
    settings,
    globalSearch,
    setGlobalSearch,
    addProduct,
    editProduct,
    removeProduct,
  } = useApp()
  const { showToast } = useToast()

  const [categoryFilter, setCategoryFilter] = useState<string>('all')
  const [stockFilter, setStockFilter] = useState<string>('all')
  const [formOpen, setFormOpen] = useState(false)
  const [editingProduct, setEditingProduct] = useState<Product | null>(null)
  const [formError, setFormError] = useState('')
  const [deleteTarget, setDeleteTarget] = useState<Product | null>(null)

  const filteredProducts = useMemo(() => {
    const q = globalSearch.trim().toLowerCase()
    return products.filter((p) => {
      const matchesQuery =
        !q ||
        p.name.toLowerCase().includes(q) ||
        p.sku.toLowerCase().includes(q) ||
        p.barcode.toLowerCase().includes(q) ||
        p.brand.toLowerCase().includes(q)

      const matchesCategory = categoryFilter === 'all' || p.category === categoryFilter
      const status = getStockStatus(p)
      const matchesStock = stockFilter === 'all' || status === stockFilter

      return matchesQuery && matchesCategory && matchesStock
    })
  }, [products, globalSearch, categoryFilter, stockFilter])

  const hasActiveFilters =
    Boolean(globalSearch.trim()) || categoryFilter !== 'all' || stockFilter !== 'all'

  const openCreate = () => {
    setEditingProduct(null)
    setFormError('')
    setFormOpen(true)
  }

  const openEdit = (product: Product) => {
    setEditingProduct(product)
    setFormError('')
    setFormOpen(true)
  }

  const handleSubmit = (input: ProductInput) => {
    if (editingProduct) {
      const res = editProduct(editingProduct.id, input)
      if (!res.ok) {
        setFormError(res.error ?? 'Could not update product.')
        return
      }
      showToast({
        variant: 'success',
        title: 'Product updated',
        description: `${input.name} (${input.sku}) saved.`,
      })
    } else {
      const res = addProduct(input)
      if (!res.ok) {
        setFormError(res.error ?? 'Could not create product.')
        return
      }
      showToast({
        variant: 'success',
        title: 'Product added',
        description: `${input.name} is now available in POS and Inventory.`,
      })
    }
    setFormOpen(false)
  }

  const handleDeleteConfirm = () => {
    if (!deleteTarget) return
    removeProduct(deleteTarget.id)
    showToast({
      variant: 'info',
      title: 'Product deleted',
      description: `${deleteTarget.name} (${deleteTarget.sku}) removed from catalog.`,
    })
    setDeleteTarget(null)
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Product Catalog"
        description={`Manage ${products.length} SKUs across ${PRODUCT_CATEGORIES.length} retail categories.`}
        actions={
          <Button onClick={openCreate}>
            <Plus className="h-4 w-4" />
            Add Product
          </Button>
        }
      />

      {/* Filter Bar */}
      <Card>
        <CardContent className="p-4">
          <div className="grid gap-3 md:grid-cols-12">
            <div className="relative md:col-span-6">
              <Search className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-slate-400" />
              <Input
                value={globalSearch}
                onChange={(e) => setGlobalSearch(e.target.value)}
                placeholder="Filter by product name, brand, SKU, or barcode..."
                aria-label="Filter products"
                className="pl-9"
              />
            </div>

            <div className="md:col-span-3">
              <Select value={categoryFilter} onValueChange={setCategoryFilter}>
                <SelectTrigger aria-label="Filter by category">
                  <SelectValue placeholder="All Categories" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All Categories</SelectItem>
                  {PRODUCT_CATEGORIES.map((cat) => (
                    <SelectItem key={cat} value={cat}>
                      {cat}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>

            <div className="md:col-span-3">
              <Select value={stockFilter} onValueChange={setStockFilter}>
                <SelectTrigger aria-label="Filter by stock status">
                  <SelectValue placeholder="All Stock Status" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All Stock Status</SelectItem>
                  <SelectItem value="in_stock">In Stock</SelectItem>
                  <SelectItem value="low_stock">Low Stock</SelectItem>
                  <SelectItem value="out_of_stock">Out of Stock</SelectItem>
                </SelectContent>
              </Select>
            </div>
          </div>

          <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-3 text-xs text-slate-500">
            <span className="tabular-nums">
              Showing <strong className="text-slate-900">{filteredProducts.length}</strong> of{' '}
              <strong className="text-slate-900">{products.length}</strong> products
            </span>
            {hasActiveFilters && (
              <button
                type="button"
                onClick={() => {
                  setGlobalSearch('')
                  setCategoryFilter('all')
                  setStockFilter('all')
                }}
                className="font-medium text-[#059669] hover:underline"
              >
                Reset filters
              </button>
            )}
          </div>
        </CardContent>
      </Card>

      {/* Product Table */}
      <Card className="min-w-0 overflow-hidden">
        {filteredProducts.length === 0 ? (
          <div className="p-6">
            <EmptyState
              icon={Package}
              title="No matching products"
              description="No catalog SKUs match your active search query or filters. Clear filters to view all items or add a new SKU."
              action={
                <Button
                  variant="outline"
                  onClick={() => {
                    setGlobalSearch('')
                    setCategoryFilter('all')
                    setStockFilter('all')
                  }}
                >
                  Clear Filters
                </Button>
              }
            />
          </div>
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Product & Brand</TableHead>
                <TableHead>SKU / Barcode</TableHead>
                <TableHead>Category</TableHead>
                <TableHead>Variant</TableHead>
                <TableHead className="text-right">Cost</TableHead>
                <TableHead className="text-right">Price</TableHead>
                <TableHead className="text-right">Stock</TableHead>
                <TableHead>Status</TableHead>
                <TableHead className="text-right">Actions</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {filteredProducts.map((product) => {
                const margin = getMarginPercent(product.purchasePrice, product.sellingPrice)
                const status = getStockStatus(product)
                return (
                  <TableRow key={product.id}>
                    <TableCell>
                      <div className="min-w-[190px]">
                        <p className="font-medium text-slate-900">{product.name}</p>
                        <p className="text-xs text-slate-500">{product.brand}</p>
                      </div>
                    </TableCell>
                    <TableCell className="whitespace-nowrap">
                      <p className="font-mono text-xs font-medium text-slate-800">{product.sku}</p>
                      <p className="font-mono text-[11px] text-slate-500">{product.barcode}</p>
                    </TableCell>
                    <TableCell className="whitespace-nowrap text-xs text-slate-600">
                      {product.category}
                    </TableCell>
                    <TableCell className="whitespace-nowrap text-xs text-slate-600">
                      <p>{product.colour}</p>
                      <p className="text-[11px] text-slate-400">{product.size}</p>
                    </TableCell>
                    <TableCell className="tabular-nums whitespace-nowrap text-right text-xs text-slate-500">
                      {formatINR(product.purchasePrice)}
                    </TableCell>
                    <TableCell className="tabular-nums whitespace-nowrap text-right">
                      <p className="font-semibold text-slate-900">
                        {formatINR(product.sellingPrice)}
                      </p>
                      <p className="text-[11px] text-emerald-700">{margin}% margin</p>
                    </TableCell>
                    <TableCell className="tabular-nums whitespace-nowrap text-right">
                      <p className="font-semibold text-slate-900">{product.stockQuantity}</p>
                      <p className="text-[11px] text-slate-400">Min {product.reorderThreshold}</p>
                    </TableCell>
                    <TableCell className="whitespace-nowrap">
                      <StockStatusBadge status={status} />
                    </TableCell>
                    <TableCell className="whitespace-nowrap text-right">
                      <div className="inline-flex items-center gap-1">
                        <Button
                          variant="ghost"
                          size="icon"
                          aria-label={`Edit ${product.name}`}
                          onClick={() => openEdit(product)}
                        >
                          <Edit2 className="h-4 w-4" />
                        </Button>
                        <Button
                          variant="ghost"
                          size="icon"
                          aria-label={`Delete ${product.name}`}
                          className="text-red-600 hover:bg-red-50 hover:text-red-700"
                          onClick={() => setDeleteTarget(product)}
                        >
                          <Trash2 className="h-4 w-4" />
                        </Button>
                      </div>
                    </TableCell>
                  </TableRow>
                )
              })}
            </TableBody>
          </Table>
        )}
      </Card>

      <ProductFormDialog
        open={formOpen}
        onOpenChange={setFormOpen}
        editingProduct={editingProduct}
        defaultThreshold={settings.defaultReorderThreshold}
        serverError={formError}
        onSubmitProduct={handleSubmit}
      />

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        onOpenChange={(open) => {
          if (!open) setDeleteTarget(null)
        }}
        title="Delete Product?"
        description={
          deleteTarget
            ? `This will remove "${deleteTarget.name}" (${deleteTarget.sku}) from the active product catalog. Historical transactions will still retain item snapshots.`
            : ''
        }
        confirmLabel="Delete Product"
        onConfirm={handleDeleteConfirm}
      />
    </div>
  )
}

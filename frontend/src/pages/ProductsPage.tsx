import { useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Ban, Barcode, Download, Edit2, FolderPlus, Loader2, Package, Plus, Printer, Search, Upload } from 'lucide-react'
import { BarcodePrintModal } from '@/components/products/BarcodePrintModal'
import { ProductFormDialog } from '@/components/products/ProductFormDialog'
import { ProductPricingDialog } from '@/components/products/ProductPricingDialog'
import { ProductImportModal } from '@/components/products/ProductImportModal'
import { importExportService } from '@/services/importExportService'
import { ConfirmDialog } from '@/components/shared/ConfirmDialog'
import { EmptyState } from '@/components/shared/EmptyState'
import { PageHeader } from '@/components/shared/PageHeader'
import { StockStatusBadge } from '@/components/shared/StockStatusBadge'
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
import { useToast } from '@/hooks/useToast'
import type { Product, ProductInput, ProductUpdateInput } from '@/types'
import { getMarginPercent, getStockStatus } from '@/utils/calculations'
import { formatINR } from '@/utils/formatters'

export function ProductsPage() {
  const {
    user,
    categories,
    products,
    settings,
    isLoadingData,
    globalSearch,
    setGlobalSearch,
    addProduct,
    editProduct,
    removeProduct,
  } = useApp()
  const { showToast } = useToast()
  const navigate = useNavigate()

  const isAdmin = user?.role === 'admin'

  const [categoryFilter, setCategoryFilter] = useState<string>('all')
  const [stockFilter, setStockFilter] = useState<string>('all')
  const [formOpen, setFormOpen] = useState(false)
  const [editingProduct, setEditingProduct] = useState<Product | null>(null)
  const [pricingProduct, setPricingProduct] = useState<Product | null>(null)
  const [formError, setFormError] = useState('')
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [deleteTarget, setDeleteTarget] = useState<Product | null>(null)
  const [selectedIds, setSelectedIds] = useState<Record<string, boolean>>({})
  const [printProducts, setPrintProducts] = useState<Product[]>([])
  const [printModalOpen, setPrintModalOpen] = useState(false)
  const [importModalOpen, setImportModalOpen] = useState(false)

  const filteredProducts = useMemo(() => {
    const q = globalSearch.trim().toLowerCase()
    return products.filter((p) => {
      const matchesQuery =
        !q ||
        p.name.toLowerCase().includes(q) ||
        p.sku.toLowerCase().includes(q) ||
        p.barcode.toLowerCase().includes(q) ||
        p.brand.toLowerCase().includes(q) ||
        (p.hsnCode ?? '').toLowerCase().includes(q)

      const matchesCategory = categoryFilter === 'all' || p.category === categoryFilter
      const status = getStockStatus(p)
      const matchesStock = stockFilter === 'all' || status === stockFilter

      return matchesQuery && matchesCategory && matchesStock
    })
  }, [products, globalSearch, categoryFilter, stockFilter])

  const selectedProducts = useMemo(
    () => products.filter((p) => selectedIds[p.id]),
    [products, selectedIds],
  )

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

  const toggleSelect = (id: string) => {
    setSelectedIds((prev) => ({ ...prev, [id]: !prev[id] }))
  }

  const toggleSelectAllFiltered = () => {
    const allSelected =
      filteredProducts.length > 0 && filteredProducts.every((p) => selectedIds[p.id])
    if (allSelected) {
      const next = { ...selectedIds }
      for (const p of filteredProducts) delete next[p.id]
      setSelectedIds(next)
    } else {
      const next = { ...selectedIds }
      for (const p of filteredProducts) next[p.id] = true
      setSelectedIds(next)
    }
  }

  const openPrintFor = (items: Product[]) => {
    if (items.length === 0) return
    setPrintProducts(items)
    setPrintModalOpen(true)
  }

  const handleSubmit = async (input: ProductInput) => {
    setIsSubmitting(true)
    setFormError('')
    try {
      if (editingProduct) {
        const updatePayload: ProductUpdateInput = {
          name: input.name,
          sku: input.sku,
          barcode: input.barcode,
          barcodeSource: input.barcodeSource,
          categoryId: input.categoryId,
          brand: input.brand,
          colour: input.colour,
          size: input.size,
          imageUrl: input.imageUrl ?? null,
          reorderThreshold: input.reorderThreshold,
        }
        if (isAdmin) {
          updatePayload.purchasePrice = input.purchasePrice
          updatePayload.sellingPrice = input.sellingPrice
          updatePayload.hsnCode = input.hsnCode ?? null
          updatePayload.taxRate = input.taxRate
          updatePayload.taxModeOverride = input.taxModeOverride ?? null
        }

        const res = await editProduct(editingProduct.id, updatePayload)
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
        const res = await addProduct(input)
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
    } finally {
      setIsSubmitting(false)
    }
  }

  const handleDeleteConfirm = async () => {
    if (!deleteTarget) return
    const res = await removeProduct(deleteTarget.id)
    if (!res.ok) {
      showToast({
        variant: 'error',
        title: 'Deactivation failed',
        description: res.error ?? 'Could not deactivate product.',
      })
      return
    }
    showToast({
      variant: 'info',
      title: 'Product deactivated',
      description: `${deleteTarget.name} (${deleteTarget.sku}) deactivated while preserving historical sales.`,
    })
    setDeleteTarget(null)
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Product Catalog & Barcodes"
        description={`Manage ${products.length} active SKUs across ${categories.length} retail categories.`}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            {selectedProducts.length > 0 && (
              <Button variant="outline" onClick={() => openPrintFor(selectedProducts)}>
                <Printer className="h-4 w-4" />
                Print Labels ({selectedProducts.length})
              </Button>
            )}
            <Button
              variant="outline"
              onClick={() => void importExportService.exportData('products', 'xlsx')}
            >
              <Download className="h-4 w-4" />
              Export XLSX
            </Button>
            {isAdmin && (
              <Button variant="outline" onClick={() => setImportModalOpen(true)}>
                <Upload className="h-4 w-4" />
                Import CSV/XLSX
              </Button>
            )}
            {isAdmin && (
              <Button
                onClick={openCreate}
                disabled={categories.length === 0}
                title={categories.length === 0 ? 'Create at least one category before adding products' : undefined}
              >
                <Plus className="h-4 w-4" />
                Add Product
              </Button>
            )}
          </div>
        }
      />

      {categories.length === 0 && (
        <div
          role="status"
          className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-950"
        >
          <div className="space-y-0.5">
            <p className="font-semibold">Create a category before adding products</p>
            <p className="text-amber-900">
              Every product belongs to a retail category. Create at least one category first to enable Add Product.
            </p>
          </div>
          {isAdmin && (
            <Button
              type="button"
              size="sm"
              onClick={() => navigate('/settings?section=categories&returnTo=/products')}
            >
              <FolderPlus className="h-3.5 w-3.5" />
              Create Category
            </Button>
          )}
        </div>
      )}

      {/* Filter Bar */}
      <Card>
        <CardContent className="p-4">
          <div className="grid gap-3 md:grid-cols-12">
            <div className="relative md:col-span-6">
              <Search className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-slate-400" />
              <Input
                value={globalSearch}
                onChange={(e) => setGlobalSearch(e.target.value)}
                placeholder="Filter by product name, brand, SKU, HSN, or barcode..."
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
                  {categories.map((cat) => (
                    <SelectItem key={cat.id} value={cat.name}>
                      {cat.name}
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
            <span className="tabular-nums flex items-center gap-2">
              {isLoadingData && <Loader2 className="h-3.5 w-3.5 animate-spin text-slate-400" />}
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
              title={
                categories.length === 0 && !hasActiveFilters
                  ? 'No retail categories yet'
                  : products.length === 0 && !hasActiveFilters
                    ? 'No products in your store yet'
                    : 'No matching products'
              }
              description={
                categories.length === 0 && !hasActiveFilters
                  ? 'At least one category must be created before you can add products.'
                  : products.length === 0 && !hasActiveFilters
                    ? 'Add your first retail product or import an existing CSV/XLSX catalog.'
                    : 'No active SKUs match your search query or filters. Clear filters to view all items.'
              }
              action={
                hasActiveFilters ? (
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
                ) : categories.length === 0 && isAdmin ? (
                  <Button onClick={() => navigate('/settings?section=categories&returnTo=/products')}>
                    <FolderPlus className="h-4 w-4" />
                    Create Category
                  </Button>
                ) : undefined
              }
            />
          </div>
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="w-10">
                  <input
                    type="checkbox"
                    aria-label="Select all filtered products for barcode printing"
                    checked={
                      filteredProducts.length > 0 &&
                      filteredProducts.every((p) => Boolean(selectedIds[p.id]))
                    }
                    onChange={toggleSelectAllFiltered}
                    className="h-4 w-4 rounded border-slate-300 text-[#059669]"
                  />
                </TableHead>
                <TableHead>Product & Brand</TableHead>
                <TableHead>SKU / Barcode</TableHead>
                <TableHead>Category & Tax</TableHead>
                <TableHead>Variant</TableHead>
                {isAdmin && <TableHead className="text-right">Cost</TableHead>}
                <TableHead className="text-right">Price</TableHead>
                <TableHead className="text-right">Stock</TableHead>
                <TableHead>Status</TableHead>
                <TableHead className="text-right">Actions</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {filteredProducts.map((product) => {
                const margin =
                  isAdmin && product.purchasePrice != null
                    ? getMarginPercent(product.purchasePrice, product.sellingPrice)
                    : null
                const status = getStockStatus(product)
                return (
                  <TableRow key={product.id}>
                    <TableCell>
                      <input
                        type="checkbox"
                        aria-label={`Select ${product.name} for barcode printing`}
                        checked={Boolean(selectedIds[product.id])}
                        onChange={() => toggleSelect(product.id)}
                        className="h-4 w-4 rounded border-slate-300 text-[#059669]"
                      />
                    </TableCell>
                    <TableCell>
                      <div className="flex min-w-[190px] items-center gap-2.5">
                        {product.imageUrl && (
                          <img
                            src={product.imageUrl}
                            alt={product.name}
                            className="h-9 w-9 shrink-0 rounded border border-slate-200 object-cover"
                          />
                        )}
                        <div className="min-w-0">
                          <p className="min-w-32 whitespace-normal break-words font-medium text-slate-900">{product.name}</p>
                          <p className="text-xs text-slate-500">{product.brand}</p>
                        </div>
                      </div>
                    </TableCell>
                    <TableCell className="whitespace-nowrap">
                      <p className="font-mono text-xs font-medium text-slate-800">{product.sku}</p>
                      <div className="flex items-center gap-1.5">
                        <p className="font-mono text-[11px] text-slate-500">{product.barcode}</p>
                        {product.barcodeSource === 'INTERNAL' && (
                          <Badge variant="outline" className="px-1 py-0 text-[9px]">
                            Code128
                          </Badge>
                        )}
                      </div>
                    </TableCell>
                    <TableCell className="whitespace-nowrap text-xs text-slate-600">
                      <p>{product.category}</p>
                      <p className="text-[11px] text-slate-400">
                        {product.taxRate ?? 0}% GST{product.hsnCode ? ` · HSN ${product.hsnCode}` : ''}
                      </p>
                    </TableCell>
                    <TableCell className="whitespace-nowrap text-xs text-slate-600">
                      <p>{product.colour}</p>
                      <p className="text-[11px] text-slate-400">{product.size}</p>
                    </TableCell>
                    {isAdmin && (
                      <TableCell className="tabular-nums whitespace-nowrap text-right text-xs text-slate-500">
                        {product.purchasePrice != null ? formatINR(product.purchasePrice) : '—'}
                      </TableCell>
                    )}
                    <TableCell className="tabular-nums whitespace-nowrap text-right">
                      <p className="font-semibold text-slate-900">
                        {formatINR(product.sellingPrice)}
                      </p>
                      {margin != null && (
                        <p className="text-[11px] text-emerald-700">{margin}% margin</p>
                      )}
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
                          aria-label={`Print barcode label for ${product.name}`}
                          title="Print barcode label"
                          onClick={() => openPrintFor([product])}
                        >
                          <Barcode className="h-4 w-4 text-slate-600" />
                        </Button>
                        <Button
                          variant="ghost"
                          size="icon"
                          aria-label={`Edit ${product.name}`}
                          onClick={() => openEdit(product)}
                        >
                          <Edit2 className="h-4 w-4" />
                        </Button>
                        {isAdmin && <Button size="sm" variant="ghost" onClick={() => setPricingProduct(product)}>Pricing</Button>}
                        {isAdmin && (
                          <Button
                            variant="ghost"
                            size="icon"
                            aria-label={`Deactivate ${product.name}`}
                            title="Deactivate product"
                            className="text-red-600 hover:bg-red-50 hover:text-red-700"
                            onClick={() => setDeleteTarget(product)}
                          >
                            <Ban className="h-4 w-4" />
                          </Button>
                        )}
                      </div>
                    </TableCell>
                  </TableRow>
                )
              })}
            </TableBody>
          </Table>
        )}
      </Card>

      {pricingProduct && <ProductPricingDialog product={pricingProduct} onClose={() => setPricingProduct(null)} />}
      <ProductFormDialog
        open={formOpen}
        onOpenChange={setFormOpen}
        editingProduct={editingProduct}
        categories={categories}
        canEditPricing={isAdmin}
        defaultThreshold={settings.defaultReorderThreshold}
        defaultTaxRate={settings.defaultTaxRate}
        serverError={formError}
        isSubmitting={isSubmitting}
        onSubmitProduct={handleSubmit}
      />

      <BarcodePrintModal
        open={printModalOpen}
        onOpenChange={setPrintModalOpen}
        products={printProducts}
        settings={settings}
      />

      <ProductImportModal open={importModalOpen} onOpenChange={setImportModalOpen} />

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        onOpenChange={(open) => {
          if (!open) setDeleteTarget(null)
        }}
        title="Deactivate Product?"
        description={
          deleteTarget
            ? `This will deactivate "${deleteTarget.name}" (${deleteTarget.sku}) from active POS sales while preserving all historical invoices and price snapshots.`
            : ''
        }
        confirmLabel="Deactivate Product"
        onConfirm={() => void handleDeleteConfirm()}
      />
    </div>
  )
}

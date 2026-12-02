import { useMemo, useState } from 'react'
import {
  AlertTriangle,
  Boxes,
  Download,
  History,
  IndianRupee,
  PackageX,
  Search,
  SlidersHorizontal,
} from 'lucide-react'
import { StockAdjustmentDialog } from '@/components/inventory/StockAdjustmentDialog'
import { EmptyState } from '@/components/shared/EmptyState'
import { KpiCard } from '@/components/shared/KpiCard'
import { PageHeader } from '@/components/shared/PageHeader'
import { StockStatusBadge } from '@/components/shared/StockStatusBadge'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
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
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { useApp } from '@/hooks/useApp'
import { useToast } from '@/hooks/useToast'
import { importExportService } from '@/services/importExportService'
import type { Product } from '@/types'
import { getStockStatus } from '@/utils/calculations'
import { formatIndianDateTime, formatIndianNumber, formatINR } from '@/utils/formatters'

export function InventoryPage() {
  const { user, products, stockAdjustments, inventorySummary, adjustProductStock } = useApp()
  const isAdmin = user?.role === 'admin'
  const { showToast } = useToast()

  const [statusFilter, setStatusFilter] = useState<'all' | 'low_stock' | 'out_of_stock'>('all')
  const [movementTypeFilter, setMovementTypeFilter] = useState<string>('all')
  const [searchQuery, setSearchQuery] = useState('')
  const [adjustTarget, setAdjustTarget] = useState<Product | null>(null)

  const filteredMovements = useMemo(
    () =>
      movementTypeFilter === 'all'
        ? stockAdjustments
        : stockAdjustments.filter((m) => m.movementType === movementTypeFilter),
    [stockAdjustments, movementTypeFilter],
  )

  const filteredProducts = useMemo(() => {
    const q = searchQuery.trim().toLowerCase()
    return products
      .filter((p) => {
        const status = getStockStatus(p)
        const matchesStatus = statusFilter === 'all' ? true : status === statusFilter
        const matchesQuery =
          !q ||
          p.name.toLowerCase().includes(q) ||
          p.sku.toLowerCase().includes(q) ||
          p.category.toLowerCase().includes(q)
        return matchesStatus && matchesQuery
      })
      .sort((a, b) => a.stockQuantity - b.stockQuantity)
  }, [products, statusFilter, searchQuery])

  const handleConfirmAdjustment = async (
    productId: string,
    quantityChange: number,
    reason: string,
  ) => {
    const res = await adjustProductStock(productId, quantityChange, reason)
    if (res.ok && res.data) {
      showToast({
        variant: 'success',
        title: 'Inventory adjusted',
        description: `${res.data.productName}: ${res.data.previousQuantity} → ${res.data.newQuantity} units.`,
      })
    }
    return res
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Inventory Management"
        description="Monitor WAC stock valuation, low-stock alerts, purchase receipts, returns, and audit movements."
        actions={
          <Button
            variant="outline"
            onClick={() => void importExportService.exportData('inventory', 'xlsx')}
          >
            <Download className="h-4 w-4" />
            Export Inventory XLSX
          </Button>
        }
      />

      {/* Valuation & Health KPIs */}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard
          title="Available Stock Units"
          value={formatIndianNumber(inventorySummary.totalUnits)}
          subtitle={`Across ${products.length} active SKUs`}
          icon={Boxes}
          tone="navy"
        />
        {isAdmin ? (
          <KpiCard
            title="Inventory Value (WAC Cost)"
            value={formatINR(inventorySummary.costValue ?? 0)}
            subtitle={`Retail value ${formatINR(inventorySummary.retailValue)}`}
            icon={IndianRupee}
            tone="emerald"
          />
        ) : (
          <KpiCard
            title="Retail Stock Value"
            value={formatINR(inventorySummary.retailValue)}
            subtitle="Active catalog selling valuation"
            icon={IndianRupee}
            tone="emerald"
          />
        )}
        <KpiCard
          title="Low-Stock Items"
          value={String(inventorySummary.lowStockCount)}
          subtitle="At or below reorder threshold"
          icon={AlertTriangle}
          tone="amber"
        />
        <KpiCard
          title="Out-of-Stock Items"
          value={String(inventorySummary.outOfStockCount)}
          subtitle="Unavailable in POS checkout"
          icon={PackageX}
          tone="red"
        />
      </div>

      <Tabs defaultValue="levels">
        <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
          <TabsList>
            <TabsTrigger value="levels">Stock Levels ({products.length})</TabsTrigger>
            <TabsTrigger value="history">
              Stock Movements ({stockAdjustments.length})
            </TabsTrigger>
          </TabsList>

          <div className="flex flex-wrap items-center gap-2">
            <Button
              size="sm"
              variant={statusFilter === 'all' ? 'default' : 'outline'}
              onClick={() => setStatusFilter('all')}
            >
              All ({products.length})
            </Button>
            <Button
              size="sm"
              variant={statusFilter === 'low_stock' ? 'default' : 'outline'}
              onClick={() => setStatusFilter('low_stock')}
            >
              Low Stock ({inventorySummary.lowStockCount})
            </Button>
            <Button
              size="sm"
              variant={statusFilter === 'out_of_stock' ? 'destructive' : 'outline'}
              onClick={() => setStatusFilter('out_of_stock')}
            >
              Out of Stock ({inventorySummary.outOfStockCount})
            </Button>
          </div>
        </div>

        <TabsContent value="levels">
          <Card className="min-w-0 overflow-hidden">
            <CardHeader className="flex flex-col gap-3 border-b border-slate-100 pb-4 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <CardTitle>Live Stock & Valuation Ledger</CardTitle>
                <CardDescription>
                  Negative stock is blocked at both API validation and PostgreSQL CHECK constraint levels.
                </CardDescription>
              </div>
              <div className="relative sm:w-64">
                <Search className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-slate-400" />
                <Input
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Search SKU or product..."
                  aria-label="Search inventory products"
                  className="pl-9"
                />
              </div>
            </CardHeader>

            {filteredProducts.length === 0 ? (
              <div className="p-6">
                <EmptyState
                  icon={Boxes}
                  title="No matching inventory items"
                  description="Adjust your stock status filter or search query to inspect SKU levels."
                  action={
                    <Button
                      variant="outline"
                      onClick={() => {
                        setSearchQuery('')
                        setStatusFilter('all')
                      }}
                    >
                      Reset Filters
                    </Button>
                  }
                />
              </div>
            ) : (
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Product</TableHead>
                    <TableHead>Category</TableHead>
                    <TableHead className="text-right">Available</TableHead>
                    <TableHead className="text-right">Threshold</TableHead>
                    <TableHead className="text-right">
                      {isAdmin ? 'Stock Value (WAC Cost)' : 'Retail Value'}
                    </TableHead>
                    <TableHead>Status</TableHead>
                    <TableHead className="text-right">Action</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {filteredProducts.map((product) => (
                    <TableRow key={product.id}>
                      <TableCell>
                        <div className="min-w-[180px]">
                          <p className="font-medium text-slate-900">{product.name}</p>
                          <p className="font-mono text-xs text-slate-500">{product.sku}</p>
                        </div>
                      </TableCell>
                      <TableCell className="whitespace-nowrap text-xs text-slate-600">
                        {product.category}
                      </TableCell>
                      <TableCell className="tabular-nums whitespace-nowrap text-right font-semibold text-slate-900">
                        {product.stockQuantity}
                      </TableCell>
                      <TableCell className="tabular-nums whitespace-nowrap text-right text-xs text-slate-500">
                        {product.reorderThreshold}
                      </TableCell>
                      <TableCell className="tabular-nums whitespace-nowrap text-right text-sm text-slate-800">
                        {formatINR(
                          isAdmin && product.purchasePrice != null
                            ? product.stockQuantity * product.purchasePrice
                            : product.stockQuantity * product.sellingPrice,
                        )}
                      </TableCell>
                      <TableCell className="whitespace-nowrap">
                        <StockStatusBadge status={getStockStatus(product)} />
                      </TableCell>
                      <TableCell className="whitespace-nowrap text-right">
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => setAdjustTarget(product)}
                        >
                          <SlidersHorizontal className="h-3.5 w-3.5" />
                          Adjust Stock
                        </Button>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            )}
          </Card>
        </TabsContent>

        <TabsContent value="history">
          <Card className="min-w-0 overflow-hidden">
            <CardHeader className="border-b border-slate-100 pb-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <CardTitle>Stock Movement Audit Log</CardTitle>
                <CardDescription>
                  Sale deductions, purchase receipts, resellable restocks, damaged write-offs, and adjustments.
                </CardDescription>
              </div>
              <div className="w-52">
                <Select value={movementTypeFilter} onValueChange={setMovementTypeFilter}>
                  <SelectTrigger aria-label="Filter movement type">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="all">All Movement Types</SelectItem>
                    <SelectItem value="SALE">POS Sale</SelectItem>
                    <SelectItem value="PURCHASE">Purchase Receipt</SelectItem>
                    <SelectItem value="RETURN_RESTOCK">Return (Resellable)</SelectItem>
                    <SelectItem value="RETURN_DAMAGED">Return (Damaged)</SelectItem>
                    <SelectItem value="RESTOCK">Manual Restock</SelectItem>
                    <SelectItem value="ADJUSTMENT">Manual Adjustment</SelectItem>
                  </SelectContent>
                </Select>
              </div>
            </CardHeader>

            {filteredMovements.length === 0 ? (
              <div className="p-6">
                <EmptyState
                  icon={History}
                  title="No stock movements recorded"
                  description="POS sales and manual stock adjustments will appear here with timestamps and reasons."
                />
              </div>
            ) : (
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Timestamp</TableHead>
                    <TableHead>Product</TableHead>
                    <TableHead>Type</TableHead>
                    <TableHead className="text-right">Change</TableHead>
                    <TableHead className="text-right">Resulting Stock</TableHead>
                    <TableHead>Reason</TableHead>
                    <TableHead>Updated By</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {filteredMovements.map((adj) => (
                    <TableRow key={adj.id}>
                      <TableCell className="whitespace-nowrap text-xs text-slate-500">
                        {formatIndianDateTime(adj.createdAt)}
                      </TableCell>
                      <TableCell>
                        <p className="font-medium text-slate-900">{adj.productName}</p>
                        <p className="font-mono text-xs text-slate-500">{adj.sku}</p>
                      </TableCell>
                      <TableCell className="whitespace-nowrap">
                        <Badge variant="outline" className="text-[10px]">
                          {adj.movementType}
                        </Badge>
                      </TableCell>
                      <TableCell className="tabular-nums whitespace-nowrap text-right">
                        <Badge variant={adj.quantityChange > 0 ? 'default' : 'destructive'}>
                          {adj.quantityChange > 0 ? `+${adj.quantityChange}` : adj.quantityChange}
                        </Badge>
                      </TableCell>
                      <TableCell className="tabular-nums whitespace-nowrap text-right text-xs text-slate-700">
                        {adj.previousQuantity} → <strong>{adj.newQuantity}</strong>
                      </TableCell>
                      <TableCell className="text-xs text-slate-700">{adj.reason}</TableCell>
                      <TableCell className="whitespace-nowrap text-xs text-slate-500">
                        {adj.adjustedBy}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            )}
          </Card>
        </TabsContent>
      </Tabs>

      <StockAdjustmentDialog
        open={Boolean(adjustTarget)}
        onOpenChange={(open) => {
          if (!open) setAdjustTarget(null)
        }}
        product={adjustTarget}
        onConfirmAdjustment={handleConfirmAdjustment}
      />
    </div>
  )
}

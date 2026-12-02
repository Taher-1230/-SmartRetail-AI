import { useEffect } from 'react'
import { Controller, useForm, useWatch } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { Loader2 } from 'lucide-react'
import { z } from 'zod'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input, Label } from '@/components/ui/input'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import type { CategoryRecord, Product, ProductInput } from '@/types'
import { getMarginPercent } from '@/utils/calculations'
import { formatINR } from '@/utils/formatters'

const productSchema = z
  .object({
    name: z.string().trim().min(2, 'Product name must be at least 2 characters'),
    sku: z
      .string()
      .trim()
      .min(3, 'SKU is required (min 3 characters)')
      .regex(/^[A-Za-z0-9-]+$/, 'SKU may only contain letters, numbers, and hyphens'),
    barcode: z
      .string()
      .trim()
      .min(6, 'Barcode must be at least 6 digits')
      .regex(/^[0-9]+$/, 'Barcode must contain digits only'),
    categoryId: z.string().min(1, 'Category is required'),
    brand: z.string().trim().min(1, 'Brand is required'),
    colour: z.string().trim().min(1, 'Colour is required'),
    size: z.string().trim().min(1, 'Size is required'),
    purchasePrice: z.coerce.number().min(1, 'Purchase price must be greater than ₹0'),
    sellingPrice: z.coerce.number().min(1, 'Selling price must be greater than ₹0'),
    stockQuantity: z.coerce.number().int('Must be a whole number').min(0, 'Stock cannot be negative'),
    reorderThreshold: z.coerce
      .number()
      .int('Must be a whole number')
      .min(0, 'Threshold cannot be negative'),
  })
  .refine((data) => data.sellingPrice >= data.purchasePrice, {
    message: 'Selling price should be at least equal to purchase price',
    path: ['sellingPrice'],
  })

type ProductFormValues = z.infer<typeof productSchema>

interface ProductFormDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  editingProduct: Product | null
  categories: CategoryRecord[]
  canEditPricing: boolean
  defaultThreshold: number
  serverError: string
  isSubmitting: boolean
  onSubmitProduct: (input: ProductInput) => Promise<void>
}

export function ProductFormDialog({
  open,
  onOpenChange,
  editingProduct,
  categories,
  canEditPricing,
  defaultThreshold,
  serverError,
  isSubmitting,
  onSubmitProduct,
}: ProductFormDialogProps) {
  const defaultCategoryId = categories[0]?.id ?? ''

  const {
    register,
    control,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<ProductFormValues>({
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    resolver: zodResolver(productSchema) as any,
    defaultValues: {
      name: '',
      sku: '',
      barcode: '',
      categoryId: defaultCategoryId,
      brand: '',
      colour: '',
      size: '',
      purchasePrice: 500,
      sellingPrice: 899,
      stockQuantity: 10,
      reorderThreshold: defaultThreshold,
    },
  })

  const watchedCost = useWatch({ control, name: 'purchasePrice' })
  const watchedPrice = useWatch({ control, name: 'sellingPrice' })
  const liveMargin = getMarginPercent(Number(watchedCost) || 0, Number(watchedPrice) || 0)
  const liveProfit = (Number(watchedPrice) || 0) - (Number(watchedCost) || 0)

  useEffect(() => {
    if (open) {
      if (editingProduct) {
        reset({
          name: editingProduct.name,
          sku: editingProduct.sku,
          barcode: editingProduct.barcode,
          categoryId: editingProduct.categoryId,
          brand: editingProduct.brand,
          colour: editingProduct.colour,
          size: editingProduct.size,
          purchasePrice: editingProduct.purchasePrice,
          sellingPrice: editingProduct.sellingPrice,
          stockQuantity: editingProduct.stockQuantity,
          reorderThreshold: editingProduct.reorderThreshold,
        })
      } else {
        reset({
          name: '',
          sku: `SR-NEW-${Math.floor(100 + Math.random() * 899)}`,
          barcode: `8901425${Math.floor(100000 + Math.random() * 899999)}`,
          categoryId: categories[0]?.id ?? '',
          brand: '',
          colour: '',
          size: '',
          purchasePrice: 500,
          sellingPrice: 899,
          stockQuantity: 10,
          reorderThreshold: defaultThreshold,
        })
      }
    }
  }, [open, editingProduct, categories, defaultThreshold, reset])

  const onValid = async (values: ProductFormValues) => {
    await onSubmitProduct(values)
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-2xl">
        <DialogHeader>
          <DialogTitle>{editingProduct ? 'Edit Product' : 'Add New Product'}</DialogTitle>
          <DialogDescription>
            {editingProduct
              ? 'Update product specifications and reorder threshold.'
              : 'Register a new SKU with unique barcode for POS billing and inventory.'}
          </DialogDescription>
        </DialogHeader>

        <form onSubmit={handleSubmit(onValid)} className="space-y-5">
          {serverError && (
            <div
              role="alert"
              className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs font-medium text-red-700"
            >
              {serverError}
            </div>
          )}

          {/* Section 1: Catalog Identity */}
          <div className="space-y-3">
            <p className="border-b border-slate-100 pb-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
              Catalog Identity
            </p>
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-1.5 sm:col-span-2">
                <Label htmlFor="prod-name">Product Name</Label>
                <Input
                  id="prod-name"
                  placeholder="e.g., Bridal Zardozi Embroidered Potli Bag"
                  {...register('name')}
                />
                {errors.name && <p className="text-xs text-red-600">{errors.name.message}</p>}
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="prod-sku">SKU</Label>
                <Input
                  id="prod-sku"
                  className="font-mono"
                  placeholder="SR-WM-010"
                  {...register('sku')}
                />
                {errors.sku && <p className="text-xs text-red-600">{errors.sku.message}</p>}
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="prod-barcode">Unique Barcode (EAN)</Label>
                <Input
                  id="prod-barcode"
                  className="font-mono"
                  placeholder="8901425009999"
                  {...register('barcode')}
                />
                {errors.barcode && <p className="text-xs text-red-600">{errors.barcode.message}</p>}
              </div>
            </div>
          </div>

          {/* Section 2: Attributes */}
          <div className="space-y-3">
            <p className="border-b border-slate-100 pb-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
              Attributes & Variant
            </p>
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-1.5">
                <Label htmlFor="prod-category">Category</Label>
                <Controller
                  control={control}
                  name="categoryId"
                  render={({ field }) => (
                    <Select value={field.value} onValueChange={field.onChange}>
                      <SelectTrigger id="prod-category">
                        <SelectValue placeholder="Select category" />
                      </SelectTrigger>
                      <SelectContent>
                        {categories.map((cat) => (
                          <SelectItem key={cat.id} value={cat.id}>
                            {cat.name}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  )}
                />
                {errors.categoryId && (
                  <p className="text-xs text-red-600">{errors.categoryId.message}</p>
                )}
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="prod-brand">Brand</Label>
                <Input
                  id="prod-brand"
                  placeholder="e.g., Lavie, Skybags, Vastra Kala"
                  {...register('brand')}
                />
                {errors.brand && <p className="text-xs text-red-600">{errors.brand.message}</p>}
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="prod-colour">Colour</Label>
                <Input id="prod-colour" placeholder="e.g., Crimson Red" {...register('colour')} />
                {errors.colour && <p className="text-xs text-red-600">{errors.colour.message}</p>}
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="prod-size">Size</Label>
                <Input
                  id="prod-size"
                  placeholder="e.g., Medium, 55 cm, Pack of 10"
                  {...register('size')}
                />
                {errors.size && <p className="text-xs text-red-600">{errors.size.message}</p>}
              </div>
            </div>
          </div>

          {/* Section 3: Pricing & Stock */}
          <div className="space-y-3">
            <div className="flex items-center justify-between border-b border-slate-100 pb-1.5">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                Pricing & Inventory Control
              </p>
              <span className="tabular-nums text-[11px] font-medium text-slate-600">
                Est. Margin:{' '}
                <strong className={liveProfit >= 0 ? 'text-[#059669]' : 'text-red-600'}>
                  {liveMargin}% ({formatINR(liveProfit)}/unit)
                </strong>
              </span>
            </div>

            {editingProduct && !canEditPricing && (
              <p className="rounded border border-amber-200 bg-amber-50 px-3 py-1.5 text-[11px] text-amber-800">
                Pricing fields are locked for employee accounts. Only administrators can modify
                purchase or selling prices.
              </p>
            )}

            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-1.5">
                <Label htmlFor="prod-cost">Purchase Price (₹)</Label>
                <Input
                  id="prod-cost"
                  type="number"
                  step="0.01"
                  disabled={Boolean(editingProduct) && !canEditPricing}
                  className="tabular-nums"
                  {...register('purchasePrice')}
                />
                {errors.purchasePrice && (
                  <p className="text-xs text-red-600">{errors.purchasePrice.message}</p>
                )}
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="prod-price">Selling Price (₹)</Label>
                <Input
                  id="prod-price"
                  type="number"
                  step="0.01"
                  disabled={Boolean(editingProduct) && !canEditPricing}
                  className="tabular-nums"
                  {...register('sellingPrice')}
                />
                {errors.sellingPrice && (
                  <p className="text-xs text-red-600">{errors.sellingPrice.message}</p>
                )}
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="prod-stock">
                  {editingProduct ? 'Current Stock (Adjust via Inventory)' : 'Initial Stock Quantity'}
                </Label>
                <Input
                  id="prod-stock"
                  type="number"
                  step="1"
                  disabled={Boolean(editingProduct)}
                  className="tabular-nums"
                  {...register('stockQuantity')}
                />
                {errors.stockQuantity && (
                  <p className="text-xs text-red-600">{errors.stockQuantity.message}</p>
                )}
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="prod-threshold">Reorder Threshold</Label>
                <Input
                  id="prod-threshold"
                  type="number"
                  step="1"
                  className="tabular-nums"
                  {...register('reorderThreshold')}
                />
                {errors.reorderThreshold && (
                  <p className="text-xs text-red-600">{errors.reorderThreshold.message}</p>
                )}
              </div>
            </div>
          </div>

          <DialogFooter>
            <Button
              type="button"
              variant="outline"
              disabled={isSubmitting}
              onClick={() => onOpenChange(false)}
            >
              Cancel
            </Button>
            <Button type="submit" disabled={isSubmitting}>
              {isSubmitting ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Saving...
                </>
              ) : editingProduct ? (
                'Save Changes'
              ) : (
                'Create Product'
              )}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

import { useState } from 'react'
import { Loader2 } from 'lucide-react'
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
import type { Product } from '@/types'

const ADJUSTMENT_REASONS = [
  'Supplier restock received',
  'Physical stock count correction',
  'Damaged / defective item write-off',
  'Customer return added back to shelf',
  'Festival display allocation',
]

interface StockAdjustmentDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  product: Product | null
  onConfirmAdjustment: (
    productId: string,
    quantityChange: number,
    reason: string,
  ) => Promise<{ ok: boolean; error?: string }>
}

function StockAdjustmentForm({
  product,
  onOpenChange,
  onConfirmAdjustment,
}: {
  product: Product
  onOpenChange: (open: boolean) => void
  onConfirmAdjustment: StockAdjustmentDialogProps['onConfirmAdjustment']
}) {
  const [mode, setMode] = useState<'add' | 'remove'>('add')
  const [quantity, setQuantity] = useState('10')
  const [reasonPreset, setReasonPreset] = useState(ADJUSTMENT_REASONS[0])
  const [customReason, setCustomReason] = useState('')
  const [error, setError] = useState('')
  const [isSubmitting, setIsSubmitting] = useState(false)

  const trimmedQty = quantity.trim()
  const isWholePositive = /^\d+$/.test(trimmedQty)
  const parsedQty = isWholePositive ? Number.parseInt(trimmedQty, 10) : Number.NaN
  const delta = Number.isNaN(parsedQty) ? 0 : mode === 'add' ? parsedQty : -parsedQty
  const projectedStock = product.stockQuantity + delta

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!isWholePositive || Number.isNaN(parsedQty) || parsedQty <= 0) {
      setError('Enter a positive whole number of units.')
      return
    }
    if (projectedStock < 0) {
      setError(`Cannot deduct ${Math.abs(delta)} units. Only ${product.stockQuantity} available.`)
      return
    }
    const finalReason = customReason.trim() || reasonPreset
    setIsSubmitting(true)
    const res = await onConfirmAdjustment(product.id, delta, finalReason)
    setIsSubmitting(false)
    if (!res.ok) {
      setError(res.error ?? 'Failed to adjust stock.')
      return
    }
    onOpenChange(false)
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-4">
      {error && (
        <p
          role="alert"
          className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700"
        >
          {error}
        </p>
      )}

      <div className="grid grid-cols-2 gap-2">
        <Button
          type="button"
          variant={mode === 'add' ? 'default' : 'outline'}
          onClick={() => setMode('add')}
        >
          + Add Stock
        </Button>
        <Button
          type="button"
          variant={mode === 'remove' ? 'destructive' : 'outline'}
          onClick={() => setMode('remove')}
        >
          - Deduct Stock
        </Button>
      </div>

      <div className="space-y-1.5">
        <Label htmlFor="adj-qty">Units to {mode === 'add' ? 'Add' : 'Deduct'}</Label>
        <Input
          id="adj-qty"
          type="number"
          min="1"
          step="1"
          value={quantity}
          onChange={(e) => {
            setQuantity(e.target.value)
            setError('')
          }}
          required
        />
        <p className="text-xs text-slate-500">
          Projected new stock:{' '}
          <span
            className={
              projectedStock < 0 ? 'font-semibold text-red-600' : 'font-semibold text-slate-900'
            }
          >
            {projectedStock} units
          </span>
        </p>
      </div>

      <div className="space-y-1.5">
        <Label htmlFor="adj-reason-select">Reason</Label>
        <Select value={reasonPreset} onValueChange={setReasonPreset}>
          <SelectTrigger id="adj-reason-select">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {ADJUSTMENT_REASONS.map((r) => (
              <SelectItem key={r} value={r}>
                {r}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>

      <div className="space-y-1.5">
        <Label htmlFor="adj-custom-reason">Additional Notes (Optional)</Label>
        <Input
          id="adj-custom-reason"
          placeholder="e.g., Invoice #SUP-224 verified"
          value={customReason}
          onChange={(e) => setCustomReason(e.target.value)}
        />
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
              Updating...
            </>
          ) : (
            'Apply Adjustment'
          )}
        </Button>
      </DialogFooter>
    </form>
  )
}

export function StockAdjustmentDialog({
  open,
  onOpenChange,
  product,
  onConfirmAdjustment,
}: StockAdjustmentDialogProps) {
  if (!product) return null

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-md">
        <DialogHeader>
          <DialogTitle>Adjust Stock Quantity</DialogTitle>
          <DialogDescription>
            {product.name} ({product.sku}) · Current Stock: <strong>{product.stockQuantity}</strong>
          </DialogDescription>
        </DialogHeader>
        <StockAdjustmentForm
          key={product.id}
          product={product}
          onOpenChange={onOpenChange}
          onConfirmAdjustment={onConfirmAdjustment}
        />
      </DialogContent>
    </Dialog>
  )
}

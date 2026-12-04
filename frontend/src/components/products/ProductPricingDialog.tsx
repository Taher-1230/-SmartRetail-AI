import { useEffect, useState, type FormEvent } from 'react'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input, Label } from '@/components/ui/input'
import { pricingService, type ProductPricing, type QuantityTier } from '@/services/pricingService'
import type { Product } from '@/types'
import { formatINR } from '@/utils/formatters'

export function ProductPricingDialog({ product, onClose }: { product: Product; onClose: () => void }) {
  const [values, setValues] = useState<ProductPricing | null>(null)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => {
    const request = new AbortController()
    void pricingService.get(product.id, request.signal).then(
      (value) => { if (!request.signal.aborted) setValues(value) },
      (cause: unknown) => { if (!request.signal.aborted) setError(cause instanceof Error ? cause.message : 'Unable to load pricing.') },
    )
    return () => request.abort()
  }, [product.id])

  function changeTier(index: number, change: Partial<QuantityTier>) {
    setValues((current) => current && { ...current, tiers: current.tiers.map((tier, i) => i === index ? { ...tier, ...change } : tier) })
  }

  async function save(event: FormEvent) {
    event.preventDefault()
    if (!values) return
    setSaving(true)
    setError('')
    try {
      await pricingService.save(product.id, values)
      onClose()
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to save pricing.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <Dialog open onOpenChange={(open) => { if (!open && !saving) onClose() }}>
      <DialogContent className="max-h-[85vh] overflow-auto">
        <DialogHeader>
          <DialogTitle>Pricing for {product.name}</DialogTitle>
          <DialogDescription>Retail price {formatINR(product.sellingPrice, true)}. Wholesale customers receive the highest eligible quantity tier when one applies.</DialogDescription>
        </DialogHeader>
        {values && <form className="space-y-3" onSubmit={(event) => void save(event)}>
          <Label className="block">MRP (₹)<Input type="number" min="0.01" step="0.01" value={values.mrp ?? ''} onChange={(event) => setValues({ ...values, mrp: event.target.value || null })} /></Label>
          <Label className="block">Wholesale price (₹)<Input type="number" min="0.01" step="0.01" value={values.wholesalePrice ?? ''} onChange={(event) => setValues({ ...values, wholesalePrice: event.target.value || null })} /></Label>
          <Label className="block">Minimum wholesale quantity<Input type="number" min="1" max="1000000" required value={values.wholesaleMinQuantity || ''} onChange={(event) => setValues({ ...values, wholesaleMinQuantity: Number(event.target.value) })} /></Label>
          {values.tiers.map((tier, index) => <div className="grid grid-cols-[1fr_1fr_auto] items-end gap-2" key={index}>
            <Label className="block">Tier quantity<Input type="number" min="1" max="1000000" required value={tier.minimumQuantity || ''} onChange={(event) => changeTier(index, { minimumQuantity: Number(event.target.value) })} /></Label>
            <Label className="block">Tier price (₹)<Input type="number" min="0.01" step="0.01" required value={tier.unitPrice} onChange={(event) => changeTier(index, { unitPrice: event.target.value })} /></Label>
            <Button type="button" variant="ghost" onClick={() => setValues({ ...values, tiers: values.tiers.filter((_tier, i) => i !== index) })}>Remove</Button>
          </div>)}
          <Button type="button" variant="outline" disabled={values.tiers.length >= 20} onClick={() => setValues({ ...values, tiers: [...values.tiers, { minimumQuantity: 1, unitPrice: '' }] })}>Add quantity tier</Button>
          <DialogFooter><Button type="submit" disabled={saving}>{saving ? 'Saving…' : 'Save pricing'}</Button></DialogFooter>
        </form>}
        {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
      </DialogContent>
    </Dialog>
  )
}

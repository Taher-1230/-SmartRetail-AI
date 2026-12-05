import { useMemo, useState } from 'react'
import { Download, Printer } from 'lucide-react'
import { BarcodePreview } from '@/components/products/BarcodePreview'
import { Badge } from '@/components/ui/badge'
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
import { Switch } from '@/components/ui/switch'
import { useToast } from '@/hooks/useToast'
import { desktopBridge } from '@/runtime/desktopBridge'
import type { Product, StoreSettings } from '@/types'
import { formatINR } from '@/utils/formatters'

type LabelSize = '40x25' | '50x25' | 'A4'

interface BarcodePrintModalProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  products: Product[]
  settings: StoreSettings
}

export function BarcodePrintModal({
  open,
  onOpenChange,
  products,
  settings,
}: BarcodePrintModalProps) {
  const { showToast } = useToast()
  const [labelSize, setLabelSize] = useState<LabelSize>('50x25')
  const [showPrice, setShowPrice] = useState(true)
  const [copiesByProduct, setCopiesByProduct] = useState<Record<string, number>>({})
  const [printing, setPrinting] = useState(false)

  const labels = useMemo(() => {
    const out: Array<{ key: string; product: Product }> = []
    for (const product of products) {
      const copies = Math.min(100, Math.max(1, copiesByProduct[product.id] ?? 1))
      for (let i = 0; i < copies; i += 1) {
        out.push({ key: `${product.id}-${i}`, product })
      }
    }
    return out
  }, [products, copiesByProduct])

  if (products.length === 0) return null

  const labelDimensionsClass =
    labelSize === '40x25'
      ? 'w-[151px] min-h-[95px] p-1.5 print:w-[40mm] print:h-[25mm]'
      : labelSize === '50x25'
        ? 'w-[189px] min-h-[95px] p-2 print:w-[50mm] print:h-[25mm]'
        : 'w-full min-h-[110px] p-2.5'

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-3xl max-h-[90vh] overflow-y-auto print:max-w-none print:border-0 print:p-0 print:shadow-none">
        <DialogHeader className="no-print">
          <div className="flex items-center gap-2">
            <DialogTitle>Print Code 128 Barcode Labels</DialogTitle>
            <Badge variant="default">{labels.length} label(s)</Badge>
          </div>
          <DialogDescription>
            Configure label copies and dimensions ({labelSize === 'A4' ? 'A4 sheet grid' : `${labelSize} mm thermal sticker`}). Verify printed labels with a barcode scanner before applying stock tags.
          </DialogDescription>
        </DialogHeader>

        {/* Print Controls */}
        <div className="no-print space-y-4 rounded-md border border-slate-200 bg-slate-50 p-3">
          <div className="grid gap-3 sm:grid-cols-3">
            <div className="space-y-1">
              <Label htmlFor="label-size">Label Size</Label>
              <Select value={labelSize} onValueChange={(v) => setLabelSize(v as LabelSize)}>
                <SelectTrigger id="label-size">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="40x25">40 × 25 mm Sticker</SelectItem>
                  <SelectItem value="50x25">50 × 25 mm Sticker</SelectItem>
                  <SelectItem value="A4">A4 Sheet (3 Columns)</SelectItem>
                </SelectContent>
              </Select>
            </div>

            <div className="flex items-end gap-2 pb-1.5 sm:col-span-2">
              <Switch
                id="show-label-price"
                checked={showPrice}
                onCheckedChange={setShowPrice}
              />
              <Label htmlFor="show-label-price" className="cursor-pointer">
                Print selling price ({settings.isGstRegistered ? 'GST rate configured' : 'Retail MRP'})
              </Label>
            </div>
          </div>

          <div className="max-h-40 space-y-1.5 overflow-y-auto pr-1">
            {products.map((product) => (
              <div
                key={product.id}
                className="flex items-center justify-between gap-3 rounded bg-white px-2.5 py-1.5 text-xs border border-slate-200"
              >
                <div className="min-w-0">
                  <p className="truncate font-medium text-slate-900">{product.name}</p>
                  <p className="font-mono text-[11px] text-slate-500">
                    {product.sku} · {product.barcode}
                  </p>
                </div>
                <div className="flex shrink-0 items-center gap-2">
                  <Label htmlFor={`copies-${product.id}`} className="text-[11px] text-slate-500">
                    Copies
                  </Label>
                  <Input
                    id={`copies-${product.id}`}
                    type="number"
                    min={1}
                    max={100}
                    value={copiesByProduct[product.id] ?? 1}
                    onChange={(e) => {
                      const val = Math.min(100, Math.max(1, Number(e.target.value) || 1))
                      setCopiesByProduct((prev) => ({ ...prev, [product.id]: val }))
                    }}
                    className="h-7 w-16 text-center text-xs"
                  />
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Printable Label Grid */}
        <div
          className={
            labelSize === 'A4'
              ? 'grid grid-cols-2 gap-3 sm:grid-cols-3 print:grid-cols-3 print:gap-2'
              : 'flex flex-wrap gap-3 print:block print:space-y-1'
          }
        >
          {labels.map(({ key, product }) => (
            <div
              key={key}
              className={`break-inside-avoid rounded border border-slate-300 bg-white text-center flex flex-col items-center justify-between ${labelDimensionsClass} print:border-slate-400`}
            >
              <p className="w-full truncate text-[9px] font-semibold uppercase tracking-wide text-slate-700">
                {settings.storeName}
              </p>
              <p className="w-full truncate text-[10px] font-medium text-slate-900">
                {product.name}
              </p>
              <BarcodePreview
                value={product.barcode}
                height={labelSize === '40x25' ? 24 : 30}
                width={labelSize === '40x25' ? 1.1 : 1.3}
                fontSize={9}
                className="border-0 p-0"
              />
              <div className="flex w-full items-center justify-between px-1 text-[9px] text-slate-600">
                <span className="font-mono">{product.sku}</span>
                {showPrice && (
                  <span className="font-semibold text-slate-900">
                    {formatINR(product.sellingPrice)}
                  </span>
                )}
              </div>
            </div>
          ))}
        </div>

        <DialogFooter className="no-print flex-wrap gap-2">
          <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
            Close
          </Button>
          {desktopBridge.isDesktop() && (
            <Button
              type="button"
              variant="secondary"
              disabled={printing}
              onClick={async () => {
                setPrinting(true)
                try {
                  const res = await desktopBridge.saveDocumentPdf(
                    {
                      kind: 'barcode',
                      size: labelSize,
                      storeName: settings.storeName,
                      showPrice,
                      items: products.map((p) => ({
                        name: p.name,
                        sku: p.sku,
                        barcode: p.barcode,
                        sellingPrice: Number(p.sellingPrice),
                        copies: Math.min(100, Math.max(1, copiesByProduct[p.id] ?? 1)),
                      })),
                    },
                    `SmartRetail_Barcodes_${labelSize}.pdf`,
                  )
                  if (res?.status === 'saved') {
                    showToast({ variant: 'success', title: 'Labels PDF saved', description: res.filePath ?? '' })
                  } else if (res?.status === 'failed') {
                    showToast({ variant: 'error', title: 'Labels PDF failed', description: res.message })
                  }
                } finally {
                  setPrinting(false)
                }
              }}
            >
              <Download className="h-4 w-4" />
              Save Labels PDF
            </Button>
          )}
          <Button
            type="button"
            disabled={printing}
            onClick={async () => {
              if (!desktopBridge.isDesktop()) {
                window.print()
                return
              }
              setPrinting(true)
              try {
                const info = await desktopBridge.getRuntimeInfo()
                const res = await desktopBridge.printDocument(
                  {
                    kind: 'barcode',
                    size: labelSize,
                    storeName: settings.storeName,
                    showPrice,
                    items: products.map((p) => ({
                      name: p.name,
                      sku: p.sku,
                      barcode: p.barcode,
                      sellingPrice: Number(p.sellingPrice),
                      copies: Math.min(100, Math.max(1, copiesByProduct[p.id] ?? 1)),
                    })),
                  },
                  {
                    deviceName: info?.preferences.defaultBarcodePrinter ?? null,
                    silent: false,
                  },
                )
                if (res?.status === 'submitted') {
                  showToast({ variant: 'success', title: 'Barcode labels submitted', description: res.message })
                } else if (res?.status === 'failed') {
                  showToast({ variant: 'error', title: 'Label print failed', description: res.message })
                }
              } finally {
                setPrinting(false)
              }
            }}
          >
            <Printer className="h-4 w-4" />
            Print {labels.length} Label(s)
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

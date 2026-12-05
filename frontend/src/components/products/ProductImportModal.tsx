import { useState } from 'react'
import { CheckCircle2, Download, FileSpreadsheet, Loader2, Upload } from 'lucide-react'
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
import { useApp } from '@/hooks/useApp'
import { useToast } from '@/hooks/useToast'
import { ApiClientError } from '@/services/apiClient'
import { importExportService } from '@/services/importExportService'
import type { ImportPreviewResponse } from '@/types'
import { formatINR } from '@/utils/formatters'

interface ProductImportModalProps {
  open: boolean
  onOpenChange: (open: boolean) => void
}

export function ProductImportModal({ open, onOpenChange }: ProductImportModalProps) {
  const { refreshAll } = useApp()
  const { showToast } = useToast()

  const [preview, setPreview] = useState<ImportPreviewResponse | null>(null)
  const [loadingPreview, setLoadingPreview] = useState(false)
  const [confirming, setConfirming] = useState(false)
  const [error, setError] = useState('')

  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (!file) return
    setError('')
    setPreview(null)
    setLoadingPreview(true)
    try {
      const res = await importExportService.previewProductImport(file)
      setPreview(res)
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : 'Failed to parse uploaded file.')
    } finally {
      setLoadingPreview(false)
    }
  }

  const handleConfirm = async () => {
    if (!preview) return
    const validRows = preview.rows.filter((r) => r.valid)
    if (validRows.length === 0) return
    setConfirming(true)
    setError('')
    try {
      const res = await importExportService.confirmProductImport(validRows)
      await refreshAll()
      showToast({
        variant: 'success',
        title: 'Bulk import completed',
        description: res.message,
      })
      setPreview(null)
      onOpenChange(false)
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : 'Import confirmation failed.')
    } finally {
      setConfirming(false)
    }
  }

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (!next) {
          setPreview(null)
          setError('')
        }
        onOpenChange(next)
      }}
    >
      <DialogContent className="max-w-3xl max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>Bulk Product Import (CSV / XLSX)</DialogTitle>
          <DialogDescription>
            Download a template, upload up to 2,000 rows (max 2 MB), inspect row-level validation, and confirm creation of valid new SKUs. Existing SKUs are never overwritten silently.
          </DialogDescription>
        </DialogHeader>

        <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-slate-200 bg-slate-50 p-3">
          <div className="flex flex-wrap items-center gap-2">
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => void importExportService.downloadProductTemplate('xlsx')}
            >
              <Download className="h-3.5 w-3.5" />
              XLSX Template
            </Button>
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => void importExportService.downloadProductTemplate('csv')}
            >
              <Download className="h-3.5 w-3.5" />
              CSV Template
            </Button>
          </div>

          <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-md bg-[#059669] px-3 py-1.5 text-xs font-medium text-white hover:bg-[#047857]">
            <Upload className="h-3.5 w-3.5" />
            Upload CSV / XLSX
            <input
              type="file"
              accept=".csv,.xlsx"
              onChange={(e) => void handleFileChange(e)}
              className="sr-only"
            />
          </label>
        </div>

        {loadingPreview && (
          <div className="flex items-center justify-center py-6 text-xs text-slate-500">
            <Loader2 className="mr-2 h-4 w-4 animate-spin" />
            Validating rows against store catalog...
          </div>
        )}

        {error && (
          <p role="alert" className="rounded border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
            {error}
          </p>
        )}

        {preview && (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <Badge variant="outline">Total: {preview.totalRows}</Badge>
              <Badge variant="default">Valid: {preview.validCount}</Badge>
              {preview.invalidCount > 0 && (
                <Badge variant="destructive">Invalid: {preview.invalidCount}</Badge>
              )}
            </div>

            <div className="max-h-72 overflow-y-auto rounded border border-slate-200 divide-y divide-slate-100 text-xs">
              {preview.rows.map((row) => (
                <div
                  key={row.rowNumber}
                  className={`flex items-start justify-between gap-3 px-3 py-2 ${row.valid ? 'bg-white' : 'bg-red-50/70'}`}
                >
                  <div>
                    <p className="font-medium text-slate-900">
                      Row {row.rowNumber}: <span className="font-mono">{row.sku || '—'}</span> · {row.name || '—'}
                    </p>
                    <p className="text-[11px] text-slate-500">
                      {row.category} · Cost {formatINR(row.purchasePrice)} · Sell {formatINR(row.sellingPrice)} · Qty {row.stockQuantity}
                    </p>
                    {!row.valid && (
                      <p className="mt-1 text-[11px] font-medium text-red-700">
                        {row.errors.join(' ')}
                      </p>
                    )}
                  </div>
                  <Badge variant={row.valid ? 'default' : 'destructive'}>
                    {row.valid ? 'Ready' : 'Error'}
                  </Badge>
                </div>
              ))}
            </div>
          </div>
        )}

        <DialogFooter>
          <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
            Close
          </Button>
          <Button
            type="button"
            disabled={!preview || preview.validCount === 0 || confirming}
            onClick={() => void handleConfirm()}
          >
            {confirming ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : preview ? (
              <CheckCircle2 className="h-4 w-4" />
            ) : (
              <FileSpreadsheet className="h-4 w-4" />
            )}
            Import {preview?.validCount ?? 0} Valid Product(s)
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

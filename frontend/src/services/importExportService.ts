import { apiClient } from '@/services/apiClient'
import type { ImportPreviewResponse, ImportRowPreview } from '@/types'

export const importExportService = {
  async downloadProductTemplate(format: 'csv' | 'xlsx'): Promise<void> {
    await apiClient.downloadFile(
      `/api/import-export/products/template?format=${format}`,
      `smartretail_product_template.${format}`,
    )
  },

  async previewProductImport(file: File): Promise<ImportPreviewResponse> {
    const form = new FormData()
    form.append('file', file)
    return apiClient.postFormData<ImportPreviewResponse>('/api/import-export/products/preview', form)
  },

  async confirmProductImport(rows: ImportRowPreview[]): Promise<{ createdCount: number; message: string }> {
    return apiClient.post<{ createdCount: number; message: string }>(
      '/api/import-export/products/confirm',
      {
        rows: rows.map((r) => ({
          sku: r.sku,
          name: r.name,
          barcode: r.barcode,
          barcodeSource: r.barcodeSource,
          category: r.category,
          brand: r.brand,
          colour: r.colour,
          size: r.size,
          hsnCode: r.hsnCode,
          taxRate: r.taxRate,
          purchasePrice: r.purchasePrice,
          sellingPrice: r.sellingPrice,
          stockQuantity: r.stockQuantity,
          reorderThreshold: r.reorderThreshold,
        })),
      },
    )
  },

  async exportData(
    entity: 'products' | 'inventory' | 'sales' | 'purchases',
    format: 'csv' | 'xlsx',
    excludeDemo = false,
  ): Promise<void> {
    const q = excludeDemo ? '&excludeDemo=true' : ''
    await apiClient.downloadFile(
      `/api/import-export/export/${entity}?format=${format}${q}`,
      `smartretail_${entity}.${format}`,
    )
  },
}

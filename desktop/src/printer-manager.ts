import { BrowserWindow, dialog } from 'electron'
import * as fs from 'node:fs'
import * as path from 'node:path'
import { z } from 'zod'
import { renderCode128BSvg } from './code128'

export interface DesktopPrinterInfo {
  name: string
  displayName: string
  description: string
  isDefault?: boolean
  status?: number
}

const DECIMAL_STRING_RE = /^-?\d+(?:\.\d+)?$/

function parseFiniteDecimalInput(raw: unknown): unknown {
  if (typeof raw === 'number') {
    return Number.isFinite(raw) ? raw : NaN
  }
  if (typeof raw === 'string') {
    const trimmed = raw.trim()
    if (!trimmed || !DECIMAL_STRING_RE.test(trimmed)) return raw
    const parsed = Number(trimmed)
    return Number.isFinite(parsed) ? parsed : raw
  }
  return raw
}

function requiredDecimal(min = -999999999.99, max = 999999999.99) {
  return z.preprocess(parseFiniteDecimalInput, z.number().finite().min(min).max(max))
}

function optionalDecimal(min = 0, max = 999999999.99) {
  return z.preprocess(
    (raw) => (raw === undefined ? undefined : parseFiniteDecimalInput(raw)),
    z.number().finite().min(min).max(max).optional(),
  )
}

function nullableOptionalDecimal(min = 0, max = 100) {
  return z.preprocess(
    (raw) => (raw === undefined || raw === null ? raw : parseFiniteDecimalInput(raw)),
    z.number().finite().min(min).max(max).nullable().optional(),
  )
}

function defaultDecimal(defaultValue: number, min = 0, max = 999999999.99) {
  return z.preprocess(
    (raw) => (raw === undefined ? defaultValue : parseFiniteDecimalInput(raw)),
    z.number().finite().min(min).max(max),
  )
}

export const InvoicePrintPayloadSchema = z.object({
  kind: z.literal('invoice'),
  format: z.enum(['A4', '80MM', '58MM']),
  invoiceNumber: z.string().min(1).max(64),
  createdAt: z.string().max(64),
  billType: z.enum(['TAX_INVOICE', 'RETAIL_BILL', 'LEGACY_DEMO']),
  storeName: z.string().max(150),
  storeAddress: z.string().max(300).default(''),
  storePhone: z.string().max(40).default(''),
  storeGstin: z.string().max(32).default(''),
  customerName: z.string().max(150),
  customerPhone: z.string().max(40).default(''),
  paymentMethod: z.string().max(32),
  balanceDue: optionalDecimal(0, 999999999.99),
  advanceApplied: optionalDecimal(0, 999999999.99),
  paymentDueDate: z.string().regex(/^\d{4}-\d{2}-\d{2}$/).optional(),
  tenderDetails: z.array(z.object({ method: z.string().max(32), amount: requiredDecimal(0, 999999999.99) })).max(4).optional(),
  customerAddress: z.string().max(400).optional(),
  customerGstin: z.string().max(15).optional(),
  subtotal: requiredDecimal(0),
  discountTotal: requiredDecimal(0),
  taxAmount: requiredDecimal(0),
  cgstAmount: defaultDecimal(0),
  sgstAmount: defaultDecimal(0),
  igstAmount: defaultDecimal(0),
  totalAmount: requiredDecimal(0),
  footerText: z.string().max(300).default(''),
  returnPolicy: z.string().max(500).default(''),
  items: z
    .array(
      z.object({
        name: z.string().max(200),
        sku: z.string().max(64),
        hsnCode: z.string().max(20).optional().nullable(),
        quantity: z.number().int().positive(),
        unitPrice: requiredDecimal(0),
        taxRate: nullableOptionalDecimal(0, 100),
        lineTotal: requiredDecimal(0),
      }),
    )
    .min(1)
    .max(500),
})

export const BarcodePrintPayloadSchema = z.object({
  kind: z.literal('barcode'),
  size: z.enum(['40x25', '50x25', 'A4']),
  storeName: z.string().max(150),
  showPrice: z.boolean().default(true),
  items: z
    .array(
      z.object({
        name: z.string().max(200),
        sku: z.string().max(64),
        barcode: z.string().min(1).max(64),
        sellingPrice: requiredDecimal(0),
        copies: z.number().int().min(1).max(100),
      }),
    )
    .min(1)
    .max(100),
})

export const PrintPayloadSchema = z.discriminatedUnion('kind', [
  InvoicePrintPayloadSchema,
  BarcodePrintPayloadSchema,
])

export const PrintJobOptionsSchema = z.object({
  deviceName: z.string().max(200).nullable().optional(),
  copies: z.number().int().min(1).max(50).optional(),
  silent: z.boolean().optional(),
})

export type PrintPayload = z.infer<typeof PrintPayloadSchema>
export type PrintJobOptions = z.infer<typeof PrintJobOptionsSchema>

function pageDimensions(payload: PrintPayload): 'A4' | { width: number; height: number } {
  if (payload.kind === 'invoice') {
    if (payload.format === 'A4') return 'A4'
    return { width: payload.format === '58MM' ? 58 : 80, height: 220 }
  }
  if (payload.size === 'A4') return 'A4'
  return { width: payload.size === '40x25' ? 40 : 50, height: 25 }
}

export function pdfPageOptions(payload: PrintPayload): Electron.PrintToPDFOptions {
  const dimensions = pageDimensions(payload)
  return {
    printBackground: true,
    preferCSSPageSize: true,
    margins: { top: 0, bottom: 0, left: 0, right: 0 },
    pageSize: dimensions === 'A4' ? dimensions : {
      width: dimensions.width / 25.4,
      height: dimensions.height / 25.4,
    },
  }
}

export function escapeHtml(raw: string): string {
  return raw
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;')
}

function formatMoney(val: number): string {
  return `₹${val.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
}

export function buildIsolatedPrintHtml(payload: PrintPayload): string {
  const cspMeta =
    '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; img-src data:;" />'
  const dimensions = pageDimensions(payload)
  const pageCss = dimensions === 'A4' ? 'A4' : dimensions.width + 'mm ' + dimensions.height + 'mm'

  if (payload.kind === 'invoice') {
    const isThermal = payload.format !== 'A4'
    const widthCss = payload.format === 'A4' ? '190mm' : payload.format === '80MM' ? '74mm' : '52mm'
    const fontCss = payload.format === 'A4' ? '12px' : payload.format === '80MM' ? '11px' : '10px'
    const billHeading =
      payload.billType === 'TAX_INVOICE'
        ? 'TAX INVOICE'
        : payload.billType === 'LEGACY_DEMO'
          ? 'HISTORICAL DEMO RECORD'
          : 'ORDINARY RETAIL BILL'

    const rowsHtml = payload.items
      .map(
        (it) => `
          <tr>
            <td style="padding:3px 2px; border-bottom:1px dashed #e2e8f0;">
              <div style="font-weight:600; word-break:break-word;">${escapeHtml(it.name)}</div>
              <div style="color:#64748b; font-size:0.85em;">${escapeHtml(it.sku)}${it.hsnCode ? ` · HSN ${escapeHtml(it.hsnCode)}` : ''}${it.taxRate != null ? ` · GST ${it.taxRate}%` : ''}${isThermal ? ` · ${formatMoney(it.unitPrice)} × ${it.quantity}` : ''}</div>
            </td>
            <td style="padding:3px 2px; text-align:right; vertical-align:top; border-bottom:1px dashed #e2e8f0;">${it.quantity}</td>
            ${!isThermal ? `<td style="padding:3px 2px; text-align:right; vertical-align:top; border-bottom:1px dashed #e2e8f0;">${formatMoney(it.unitPrice)}</td>` : ''}
            <td style="padding:3px 2px; text-align:right; vertical-align:top; border-bottom:1px dashed #e2e8f0;">${formatMoney(it.lineTotal)}</td>
          </tr>`,
      )
      .join('')

    return `<!doctype html>
<html>
<head>
  <meta charset="utf-8" />
  ${cspMeta}
  <title>${escapeHtml(payload.invoiceNumber)}</title>
  <style>
    @page { size: ${pageCss}; margin: ${isThermal ? '2mm' : '10mm'}; }
    body { margin: 0; font-family: system-ui, -apple-system, 'Segoe UI', sans-serif; color: #0f172a; font-size: ${fontCss}; }
    .sheet { width: ${widthCss}; margin: 0 auto; }
    .center { text-align: center; overflow-wrap: anywhere; }
    .divider { border-top: 1px dashed #94a3b8; margin: 6px 0; }
    table { width: 100%; border-collapse: collapse; }
    .row { display: flex; justify-content: space-between; gap: 1mm; margin: 2px 0; }
    .row span:last-child { overflow-wrap: anywhere; text-align: right; }
    .bold { font-weight: 700; }
  </style>
</head>
<body>
  <div class="sheet">
    <div class="center">
      <div class="bold" style="font-size:1.15em;">${escapeHtml(payload.storeName)}</div>
      ${payload.storeAddress ? `<div style="color:#475569;">${escapeHtml(payload.storeAddress)}</div>` : ''}
      ${payload.storePhone ? `<div style="color:#475569;">Tel: ${escapeHtml(payload.storePhone)}</div>` : ''}
      ${payload.storeGstin ? `<div style="font-family:monospace;">GSTIN: ${escapeHtml(payload.storeGstin)}</div>` : ''}
      <div style="margin-top:4px; font-weight:700; letter-spacing:0.06em;">${billHeading}</div>
    </div>
    <div class="divider"></div>
    <div class="row"><span>Invoice:</span><span class="bold">${escapeHtml(payload.invoiceNumber)}</span></div>
    <div class="row"><span>Date:</span><span>${escapeHtml(payload.createdAt)}</span></div>
    <div class="row"><span>Customer:</span><span>${escapeHtml(payload.customerName)}</span></div>
    ${payload.customerPhone ? `<div class="row"><span>Phone:</span><span>${escapeHtml(payload.customerPhone)}</span></div>` : ''}
    ${payload.customerAddress ? `<div class="row"><span>Address</span><span>${escapeHtml(payload.customerAddress)}</span></div>` : ''}
    ${payload.customerGstin ? `<div class="row"><span>Customer GSTIN</span><span>${escapeHtml(payload.customerGstin)}</span></div>` : ''}
    <div class="row"><span>Mode:</span><span>${escapeHtml(payload.paymentMethod)}</span></div>
    ${(payload.tenderDetails ?? []).map((tender) => `<div class="row"><span>${escapeHtml(tender.method)}</span><span>INR ${tender.amount.toFixed(2)}</span></div>`).join('')}
    ${payload.advanceApplied ? `<div class="row"><span>Advance applied</span><span>INR ${payload.advanceApplied.toFixed(2)}</span></div>` : ''}
    ${payload.balanceDue !== undefined ? `<div class="row"><span>Outstanding</span><span>INR ${payload.balanceDue.toFixed(2)}</span></div>` : ''}
    ${payload.paymentDueDate ? `<div class="row"><span>Due date</span><span>${escapeHtml(payload.paymentDueDate)}</span></div>` : ''}
    <div class="divider"></div>
    <table>
      <thead>
        <tr style="border-bottom:1px solid #cbd5e1; text-align:left; font-size:0.9em;">
          <th>Item</th><th style="text-align:right;">Qty</th>${!isThermal ? '<th style="text-align:right;">Rate</th>' : ''}<th style="text-align:right;">Amount</th>
        </tr>
      </thead>
      <tbody>${rowsHtml}</tbody>
    </table>
    <div class="divider"></div>
    <div class="row"><span>Subtotal</span><span>${formatMoney(payload.subtotal)}</span></div>
    ${payload.discountTotal > 0 ? `<div class="row"><span>Discount</span><span>-${formatMoney(payload.discountTotal)}</span></div>` : ''}
    ${payload.cgstAmount > 0 ? `<div class="row"><span>CGST</span><span>${formatMoney(payload.cgstAmount)}</span></div>` : ''}
    ${payload.sgstAmount > 0 ? `<div class="row"><span>SGST</span><span>${formatMoney(payload.sgstAmount)}</span></div>` : ''}
    ${payload.igstAmount > 0 ? `<div class="row"><span>IGST</span><span>${formatMoney(payload.igstAmount)}</span></div>` : ''}
    ${payload.taxAmount > 0 && payload.cgstAmount === 0 && payload.sgstAmount === 0 && payload.igstAmount === 0 ? `<div class="row"><span>Tax / GST</span><span>${formatMoney(payload.taxAmount)}</span></div>` : ''}
    <div class="row bold" style="font-size:1.1em; margin-top:4px;"><span>Grand Total</span><span>${formatMoney(payload.totalAmount)}</span></div>
    ${payload.footerText ? `<div class="divider"></div><div class="center">${escapeHtml(payload.footerText)}</div>` : ''}
    ${payload.returnPolicy ? `<div class="center" style="color:#475569; margin-top:2px;">Return Policy: ${escapeHtml(payload.returnPolicy)}</div>` : ''}
  </div>
</body>
</html>`
  }

  // Barcode Label Sheet (40x25mm, 50x25mm, or A4 3-column sheet)
  const isA4 = payload.size === 'A4'
  const cellCss =
    payload.size === '40x25'
      ? 'width:100%; height:24.5mm; padding:1.3mm;'
      : payload.size === '50x25'
        ? 'width:100%; height:24.5mm; padding:1.5mm;'
        : 'width:60mm; min-height:28mm; padding:2.5mm;'

  const cardsHtml = payload.items
    .flatMap((it) => {
      const svg = renderCode128BSvg(it.barcode, payload.size === '40x25' ? 28 : 34)
      return Array.from({ length: it.copies }, () => `
        <div class="label">
          <div style="font-size:7pt; font-weight:700; text-transform:uppercase; color:#475569; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">${escapeHtml(payload.storeName)}</div>
          <div style="font-size:8pt; font-weight:600; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">${escapeHtml(it.name)}</div>
          <div style="margin:2px 0;">${svg}</div>
          <div style="display:flex; justify-content:space-between; font-size:7.5pt; font-family:monospace;">
            <span>${escapeHtml(it.barcode)}</span>
            ${payload.showPrice ? `<span style="font-weight:700;">${formatMoney(it.sellingPrice)}</span>` : ''}
          </div>
        </div>`)
    })
    .join('')

  return `<!doctype html>
<html>
<head>
  <meta charset="utf-8" />
  ${cspMeta}
  <title>Barcode Labels</title>
  <style>
    @page { size: ${pageCss}; margin: ${isA4 ? '8mm' : '0'}; }
    body { margin: 0; font-family: system-ui, -apple-system, 'Segoe UI', sans-serif; color: #0f172a; }
    .grid { ${isA4 ? 'display:flex; flex-wrap:wrap; gap:4mm;' : ''} }
    .label { box-sizing: border-box; ${cellCss} border: 0.2mm solid #cbd5e1; page-break-inside: avoid; display: flex; flex-direction: column; justify-content: space-between; }
    ${isA4 ? '' : '.label:not(:last-child) { break-after: page; }'}
  </style>
</head>
<body><div class="grid">${cardsHtml}</div></body>
</html>`
}

export async function listWindowsPrinters(win: BrowserWindow): Promise<DesktopPrinterInfo[]> {
  const printers = await win.webContents.getPrintersAsync()
  return printers.map((p) => ({
    name: p.name,
    displayName: p.displayName || p.name,
    description: p.description || '',
    // Electron 45 omits legacy printer status fields. The OS still supplies its default for printing.
    ...('isDefault' in p && typeof p.isDefault === 'boolean' ? { isDefault: p.isDefault } : {}),
    ...('status' in p && typeof p.status === 'number' ? { status: p.status } : {}),
  }))
}

async function createIsolatedPrintWindow(html: string): Promise<BrowserWindow> {
  const printWin = new BrowserWindow({
    show: false,
    width: 820,
    height: 980,
    webPreferences: {
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
      webSecurity: true,
      javascript: false,
      partition: 'smartretail-print-isolated',
    },
  })

  await printWin.loadURL(`data:text/html;charset=utf-8,${encodeURIComponent(html)}`)
  return printWin
}

export async function printIsolatedPayload(
  mainWindow: BrowserWindow,
  rawPayload: unknown,
  rawOptions: unknown,
): Promise<{ status: 'submitted' | 'cancelled' | 'failed'; message: string; deviceName?: string }> {
  const payload = PrintPayloadSchema.parse(rawPayload)
  const options = PrintJobOptionsSchema.parse(rawOptions ?? {})

  let targetPrinter: string | undefined
  if (options.deviceName && options.deviceName.trim()) {
    const installed = await listWindowsPrinters(mainWindow)
    const matched = installed.find((p) => p.name === options.deviceName?.trim())
    if (!matched) {
      return {
        status: 'failed',
        message: `Selected printer "${options.deviceName}" is not currently installed.`,
      }
    }
    targetPrinter = matched.name
  }

  const html = buildIsolatedPrintHtml(payload)
  const printWin = await createIsolatedPrintWindow(html)
  const dimensions = pageDimensions(payload)

  try {
    return await new Promise((resolve) => {
      printWin.webContents.print(
        {
          silent: false, // Silent printing remains disabled until physical hardware is verified
          printBackground: true,
          deviceName: targetPrinter,
          copies: options.copies ?? 1,
          pageSize: dimensions === 'A4' ? dimensions : {
            width: dimensions.width * 1000,
            height: dimensions.height * 1000,
          },
        },
        (success, failureReason) => {
          if (success) {
            resolve({
              status: 'submitted',
              deviceName: targetPrinter,
              message: 'Print job handed off to Windows print spooler.',
            })
          } else if (failureReason === 'cancelled') {
            resolve({ status: 'cancelled', message: 'Print dialog was cancelled.' })
          } else {
            resolve({
              status: 'failed',
              message: `Print failed: ${failureReason || 'unknown spooler error'}.`,
            })
          }
        },
      )
    })
  } finally {
    if (!printWin.isDestroyed()) {
      printWin.close()
    }
  }
}

export async function saveIsolatedPdf(
  mainWindow: BrowserWindow,
  rawPayload: unknown,
  rawFilename: unknown,
  defaultExportDir: string,
): Promise<{ status: 'saved' | 'cancelled' | 'failed'; filePath?: string; message: string }> {
  const payload = PrintPayloadSchema.parse(rawPayload)
  const cleanName = String(rawFilename || 'SmartRetail-Document.pdf')
    .replace(/[^A-Za-z0-9._-]/g, '_')
    .slice(0, 80)
  const finalName = cleanName.toLowerCase().endsWith('.pdf') ? cleanName : `${cleanName}.pdf`

  const saveRes = await dialog.showSaveDialog(mainWindow, {
    title: 'Save SmartRetail PDF',
    defaultPath: path.join(defaultExportDir, finalName),
    filters: [{ name: 'PDF Document', extensions: ['pdf'] }],
  })

  if (saveRes.canceled || !saveRes.filePath) {
    return { status: 'cancelled', message: 'PDF export cancelled.' }
  }

  const html = buildIsolatedPrintHtml(payload)
  const printWin = await createIsolatedPrintWindow(html)
  try {
    const pdfBuf = await printWin.webContents.printToPDF(pdfPageOptions(payload))
    fs.writeFileSync(saveRes.filePath, pdfBuf)
    return { status: 'saved', filePath: saveRes.filePath, message: 'PDF saved.' }
  } catch (err) {
    return {
      status: 'failed',
      message: err instanceof Error ? err.message : 'PDF rendering failed.',
    }
  } finally {
    if (!printWin.isDestroyed()) {
      printWin.close()
    }
  }
}

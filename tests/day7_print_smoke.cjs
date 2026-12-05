// This test is the entry point of a disposable app using the same Windows Electron runtime.
const { app, BrowserWindow } = require('electron')
const assert = require('node:assert/strict')
const fs = require('node:fs/promises')
const path = require('node:path')
const { buildIsolatedPrintHtml, pdfPageOptions, PrintPayloadSchema } = require('../desktop/dist/printer-manager.js')

const root = process.env.SMARTRETAIL_PRINT_QA_DIR
assert(root && path.isAbsolute(root), 'Choose a new absolute fixture output directory')
app.setPath('userData', root)
app.disableHardwareAcceleration()

const name = 'Expandable cabin travel bag with reinforced corners and adjustable cushioned shoulder strap'
const invoice = {
  kind: 'invoice', invoiceNumber: 'QA-PREVIEW-0001', billType: 'TAX_INVOICE',
  createdAt: '05 Dec 2026, 11:30 am', storeName: 'Janta Creation Acceptance Fixture',
  storeAddress: '12 Training Lane, Sample City', customerName: 'Fictional wedding customer with a long sample name',
  customerAddress: '100 Training Road, Fictional District, Test City, Near Sample Square and Community Hall',
  paymentMethod: 'Split', balanceDue: 583.75, subtotal: 1003.18, discountTotal: 0,
  taxAmount: 180.57, cgstAmount: 90.29, sgstAmount: 90.28, totalAmount: 1183.75,
  tenderDetails: [{ method: 'Cash', amount: 400 }, { method: 'UPI', amount: 200 }],
  items: [{ name, quantity: 1, sku: 'D7-TRAVEL-0001', hsnCode: '4202', unitPrice: 1003.18, lineTotal: 1183.75 }],
}

const labels = {
  kind: 'barcode', storeName: 'Janta Creation', showPrice: true,
  items: [{ name, sku: 'D7-TRAVEL-0001', barcode: 'JC-100001', sellingPrice: 1183.75, copies: 2 }],
}

async function checkPrint() {
  const win = new BrowserWindow({
    show: false, webPreferences: { contextIsolation: true, nodeIntegration: false,
      sandbox: true, javascript: false, webSecurity: true, partition: 'smartretail-print-qa' },
  })
  try {
    const decimalStringInvoice = {
      ...invoice,
      invoiceNumber: 'JC-20261205-0099',
      billType: 'TAX_INVOICE',
      customerPhone: '9876543210',
      subtotal: '1000.00',
      discountTotal: '0.00',
      taxAmount: '50.00',
      cgstAmount: '0.00',
      sgstAmount: '0.00',
      igstAmount: '50.00',
      totalAmount: '1050.00',
      advanceApplied: '200.00',
      balanceDue: '850.00',
      items: [{ name, quantity: 2, sku: 'D7-TRAVEL-0001', hsnCode: '4202', unitPrice: '500.00', taxRate: '5.00', lineTotal: '1050.00' }],
    }
    const cases = [
      ...['A4', '58MM', '80MM'].map((format) => ['invoice-' + format, { ...invoice, format }]),
      ...['A4', '58MM', '80MM'].map((format) => ['decimal-invoice-' + format, { ...decimalStringInvoice, format }]),
      ['retail-bill-A4', { ...decimalStringInvoice, billType: 'RETAIL_BILL', taxAmount: '0.00', igstAmount: '0.00', items: [{ ...decimalStringInvoice.items[0], taxRate: '0.00' }], format: 'A4' }],
      ['legacy-demo-A4', { ...decimalStringInvoice, billType: 'LEGACY_DEMO', format: 'A4' }],
      ...['40x25', '50x25', 'A4'].map((size) => ['labels-' + size, { ...labels, size }]),
    ]
    for (const [filename, input] of cases) {
      const payload = PrintPayloadSchema.parse(input)
      const html = buildIsolatedPrintHtml(payload)
      await win.loadURL('data:text/html;charset=utf-8,' + encodeURIComponent(html))
      const pdf = await win.webContents.printToPDF(pdfPageOptions(payload))
      assert(pdf.subarray(0, 4).equals(Buffer.from('%PDF')))
      await fs.writeFile(path.join(root, filename + '.pdf'), pdf)
    }
    await fs.writeFile(path.join(root, 'complete.txt'), 'Rendered ' + cases.length + ' samples with Electron ' + process.versions.electron)
  } finally {
    win.destroy()
  }
}

app.whenReady().then(checkPrint).then(
  () => app.exit(0),
  async (error) => {
    await fs.writeFile(path.join(root, 'failed.txt'), String(error.stack || error))
    app.exit(1)
  },
)

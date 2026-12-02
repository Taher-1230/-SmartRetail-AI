# SmartRetail AI — Barcode & Label Printing Guide

## 1. Supported Barcode Standards

SmartRetail AI supports two complementary barcode workflows for **Janta Creation**:

1. **Manufacturer Barcodes (`barcodeSource = "MANUFACTURER"`):**
   - Existing EAN-13, EAN-8, UPC-A, or supplier Code 128 labels printed on branded travelling bags or packaged boxes.
   - Stored verbatim (minimum 3 characters, unique across `products.barcode`).
2. **Internal Shop Barcodes (`barcodeSource = "INTERNAL"`):**
   - Used for unbranded wedding merchandise, ladies' handbags, gift hampers, and festive items without factory barcodes.
   - Allocated atomically from PostgreSQL (`document_counters.counter_key = 'JC_BARCODE'`) via `POST /api/products/generate-barcode` (`admin` only), producing sequential **Code 128** codes (`JC-100001`, `JC-100002`, ...).
   - Live Code 128 SVG preview renders immediately inside `ProductFormDialog` via `jsbarcode`.

---

## 2. Printing Barcode Labels (`BarcodePrintModal`)

From the **Products** page:
1. Check one or more products in the catalog table (or click the **Print Barcode Labels** action button).
2. Choose **Label Layout** inside `BarcodePrintModal`:
   - **40 × 25 mm** — Compact adhesive roll sticker (SKU, Code 128 bars, truncated title, `₹SellingPrice`).
   - **50 × 25 mm** — Wide retail hangtag/box sticker with brand/size subtext.
   - **A4 Sticker Sheet (3-column grid)** — Standard 21/24-up A4 office laser/inkjet adhesive sheets (`@media print` hides navigation chrome automatically).
3. Adjust copy count per selected SKU (`1..200`) and trigger browser **Print Labels**.

### Label Printer Calibration Notes
- For adhesive thermal rolls (`40×25 mm` or `50×25 mm`), select the matching paper size in the OS/browser print dialog, set **Margins: None**, and enable **Scale: 100%** (disable "Fit to page") at 203 DPI or 300 DPI so Code 128 bars remain crisp and scannable.
- Always test-scan one printed label with your USB scanner before printing a large batch.

---

## 3. POS USB Keyboard-Wedge Scanner Workflow

Most USB wired and 2.4 GHz wireless retail scanners emulate a USB HID keyboard: they emit characters rapidly followed by an `Enter` keystroke.

- **Scan Input Focus (`F2`):** Focuses the **Barcode or SKU Lookup** box on `PointOfSalePage`.
- **Hands-Free Global Capture:** Even when focus is elsewhere on the POS screen (not typing inside customer phone/notes inputs), rapid keyboard scanner bursts ending in `Enter` are routed automatically to `GET /api/products/barcode/{barcode}`.
- **Exact SKU Fallback:** Manual typing of either the barcode (`JC-100001`) or SKU (`JC-HB-001`, case-insensitive) resolves the product.
- **Repeated Scans:** Scanning the same item again increments its quantity in the active cart (capped by live stock availability) and triggers an optional Web Audio confirmation tone (toggleable in the POS header / persisted locally).

### POS Keyboard Shortcuts
| Shortcut | Action |
| --- | --- |
| `F2` | Focus Barcode / SKU scanner input |
| `F4` | Focus Product search filter |
| `F8` | Clear active cart (with confirmation if non-empty) |
| `F9` | Open Complete Checkout confirmation modal |
| `Escape` | Close active modal or clear search focus |

# SmartRetail AI — Daily Retail Workflow Guide (Janta Creation)

> **Disclaimer:** SmartRetail AI tax breakdowns (`CGST`/`SGST`/`IGST` and `Ordinary Retail Bill` vs `GST Tax Invoice` headings) are software billing utilities configurable by the store administrator. They do **not** constitute legal/CA tax certification or automated GSTN portal e-invoicing/GSTR filing. Verify applicable HSN codes, tax slabs, and statutory registration thresholds with a qualified accountant.

---

## 1. Initial Store Setup (Admin Only)

Navigate to **Settings** (`/settings`):
1. Confirm **Store Name** (`Janta Creation`).
2. Enter shop address, city/state/PIN, contact phone, and email only once verified for customer receipts.
3. Configure **Invoice Prefix** (default `JC` → produces `JC-YYYYMMDD-NNNN`).
4. **Tax Registration Mode:**
   - **Unregistered Shop (`isGstRegistered = false`):** Prints **Ordinary Retail Bill** headers with `₹0.00` GST charged across all sales.
   - **GST Registered (`isGstRegistered = true`):** Requires a valid 15-character `GSTIN`, selects default `EXCLUSIVE` vs `INCLUSIVE` pricing, and enables HSN + per-product tax slabs (`0%`, `5%`, `12%`, `18%`, `28%`) with intra-state (`CGST + SGST`) or inter-state (`IGST`) splits.
5. Set optional **Invoice Footer** and **Return Policy** text only if your shop enforces one (blank by default; nothing assumed).

---

## 2. Catalog, Barcodes & Bulk Onboarding

- **Single Product (`Products -> Add Product`):** Assign category (`Travelling Bags`, `Women's Handbags`, etc.), SKU, manufacturer barcode or click **Generate Barcode (`JC-100001+`)**, optional HSN code, and product tax rate.
- **Bulk Upload (`Products -> Import CSV/XLSX`, Admin Only):**
  1. Download the `.csv` or `.xlsx` template from `ProductImportModal`.
  2. Populate rows; blank barcodes can opt into internal barcode generation during import.
  3. Upload for **Preview & Validation** — review invalid rows before committing valid rows atomically to PostgreSQL.
- **Barcode Label Sheets:** Select SKUs in the catalog table and open **Print Barcodes** (`40×25 mm`, `50×25 mm`, or `A4`).

---

## 3. Supplier Onboarding & Stock Receipts (`Suppliers` & `Purchases`, Admin Only)

1. Add wholesale vendors on **Suppliers** (`/suppliers`) with contact person, phone, address, and optional GSTIN.
2. Create a purchase record on **Purchases** (`/purchases`):
   - Save as **Draft** while stock is in transit, or check **Confirm Receipt Immediately**.
   - Confirming (`POST /api/purchases/{id}/confirm`) acquires row locks on products, adds received units to `stock_quantity`, logs `PURCHASE` entries in `stock_movements`, and recalculates each product's **Weighted Average Cost (WAC)**:
     $$\text{WAC}_{\text{new}} = \frac{(\text{Existing Qty} \times \text{Existing Cost}) + (\text{Received Qty} \times \text{Unit Cost})}{\text{Existing Qty} + \text{Received Qty}}$$
   - If the new unit cost would exceed a product's current retail `sellingPrice`, the backend rejects confirmation (`409 BELOW_COST_SELLING`) so selling price can be reviewed first.

---

## 4. Point of Sale Billing & Receipts (`/pos`)

1. Scan barcode (`F2`) or click catalog cards to build the cart.
2. Optionally apply item-level % discount and bill-level discount (`₹ Amount` or `% Percent`), or switch supply type (`INTRA_STATE` vs `INTER_STATE`) when GST-registered.
3. Select payment tender (`Cash` with optional **Cash Received** & automatic **Change Due**, `UPI`, or `Card`) and press `F9` / **Complete Checkout**.
4. In the post-checkout **Printable Receipt Modal**:
   - Switch between **80mm Thermal**, **58mm Thermal**, and **A4 Invoice** views.
   - Click **Print** for browser `@media print` output or **Download PDF** (`jsPDF` offline vector file).
5. All store/GST/item details saved on the invoice are **immutable snapshots**; future edits to settings or product prices never alter historical receipts or `LEGACY_DEMO` Day 2 records.

---

## 5. Sales Returns, Damaged Stock & Audits (`/transactions`, Admin Only)

1. Open **Transactions** -> click **Process Return**.
2. Search by invoice number (`JC-...` or legacy `INV-...`). The modal displays remaining returnable quantities per line item.
3. For each returned item, select condition:
   - **`RESELLABLE`:** Restores sellable `stock_quantity` and logs a `RETURN_RESTOCK` stock movement.
   - **`DAMAGED`:** Records a `RETURN_DAMAGED` movement with `quantity_change = 0` so defective goods are audited without re-entering sellable shelf stock.
4. Select refund method (`Cash`, `UPI`, `Card`), enter a reason, and submit. Revenue, net profit, and category dashboards automatically deduct returned amounts and profit reversals, while the original `sales` row remains immutable.
5. Export clean **Products**, **Inventory**, **Sales**, or **Purchases** spreadsheets (`.csv` / `.xlsx`) from the respective pages as needed (`employees` receive cost-masked product/inventory exports; `sales` & `purchases` exports are `admin` only).

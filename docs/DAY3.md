# SmartRetail AI — Day 3: Advanced Retail Operations (Janta Creation)

**Store Profile:** Configured for **Janta Creation** (travelling bags, women's handbags, men's bags & accessories, wedding merchandise, decorative items, and festive/gift items).  
**Branch:** `feature/day3-retail-operations`  
**Database Migrations:** `0003_day3_p0_core_billing` and `0004_day3_p1_operations` (HEAD)

---

## 1. Day 3 Scope & Priority Delivery

### P0 — Core Billing, Store Customization, Barcodes & POS
1. **Singleton Store Settings (`store_settings`):**
   - Database-enforced single-row configuration (`singleton_key = 1` with `UNIQUE` + `CHECK` constraint).
   - Seeded cleanly with `store_name = "Janta Creation"`, `is_gst_registered = False`, `invoice_prefix = "JC"`, and blank unverified owner/address/phone/email/GSTIN/return-policy/footer fields.
   - Protected by `admin`-only `PUT /api/store-settings`; server validates optional 15-character GSTIN whenever GST registration is enabled.
2. **Atomic Document Counters (`document_counters`) & Barcode Generation:**
   - Concurrent-safe sequence table locked with `SELECT ... FOR UPDATE` + `.execution_options(populate_existing=True)` so simultaneous workers never generate duplicate internal barcodes (`JC-100001+`), invoices (`JC-YYYYMMDD-NNNN`), purchase references (`PO-YYYYMMDD-NNNN`), or return numbers (`RET-YYYYMMDD-NNNN`).
3. **Configurable Indian Retail Tax & Discount Engine (`app/utils/tax.py`):**
   - Removes the legacy hardcoded 12% GST assumption.
   - Unregistered shops (`is_gst_registered = False`) print **Ordinary Retail Bills** with `₹0.00` GST (`bill_type = 'RETAIL_BILL'`).
   - GST-registered shops support per-product tax rates (`0%–28%`), HSN codes, `EXCLUSIVE` vs `INCLUSIVE` pricing modes, and `INTRA_STATE` (CGST + SGST) vs `INTER_STATE` (IGST) breakdowns.
   - Proportional invoice discount allocation with deterministic `Decimal` (`ROUND_HALF_UP`) paise remainder distribution across items so line totals always sum exactly to invoice subtotals and grand totals.
4. **Immutable Invoice & Legacy Historical Preservation:**
   - New sales freeze `store_name_snapshot`, `store_gstin_snapshot`, tax pricing mode, per-line HSN/tax snapshots, and logo into `sales` and `sale_items` so later store/product edits never rewrite past receipts.
   - All `128` pre-existing Day 2 demonstration sales remain untouched, tagged `bill_type = 'LEGACY_DEMO'` with `NULL` store snapshots (no fabricated historical store/tax metadata).
5. **Printable Receipts, PDF Downloads & Barcode Labels (`frontend/`):**
   - `InvoicePrintModal` / `PrintableReceiptModal` supporting **A4**, **80mm**, and **58mm** print layouts (`@media print`) plus client-side `jsPDF` download (`Rs.` ASCII formatting to prevent Helvetica Rupee glyph corruption).
   - `BarcodePreview` (`jsbarcode` Code 128) & `BarcodePrintModal` for **40×25 mm**, **50×25 mm**, and **A4 Sticker Sheet** label printing.
   - USB keyboard-wedge barcode scanning with global capture listener, `F2`/`F4`/`F8`/`F9`/`Escape` POS shortcuts, duplicate-scan cart quantity increments, cash tendered/change calculation, and Web Audio confirmation/error tones.

### P1 — Operational Modules & Bulk Data Exchange
1. **Suppliers & Purchases (`suppliers`, `purchases`, `purchase_items`):**
   - Supplier CRUD with optional GSTIN validation and per-supplier purchase history (`GET /api/suppliers/{id}/purchases`).
   - Purchase drafts and atomic receipt confirmation (`POST /api/purchases/{id}/confirm`) inside one PostgreSQL transaction with row-locked inventory increments and **Weighted Average Cost (WAC)** recalculation.
   - Below-cost guardrail (`409 BELOW_COST_SELLING`) preventing weighted cost updates from silently causing below-cost retail prices unless reviewed.
2. **Sales Returns & Refunds (`sales_returns`, `return_items`):**
   - Admin-only partial/full invoice lookup (`GET /api/returns/by-invoice/{invoice_number}`) and return creation (`POST /api/returns` with `Idempotency-Key` deduplication and row locks preventing over-return across concurrent requests).
   - Separate stock paths for `RESELLABLE` (restocks sellable inventory with `RETURN_RESTOCK` audit row) vs `DAMAGED` (recorded via `RETURN_DAMAGED` movement with `quantity_change = 0`, preserving sellable stock count).
   - Dashboard revenue, gross profit, category sales, and top-product metrics net out recorded `sales_returns` totals and profit reversals.
3. **CSV / XLSX Bulk Import & Export (`app/services/import_export_service.py`):**
   - Safe XLSX loading defending against XML/zip-bomb payloads (file size, archive decompression limit, and row count caps) plus `defused`/non-formula cell neutralization against spreadsheet formula injection (`=`, `+`, `-`, `@` prefix escaping on exports).
   - Two-step import workflow (`preview` row validation before atomic `confirm`), plus employee cost-column masking on `products` and `inventory` exports and `admin`-only restrictions on `sales`/`purchases` exports.

---

## 2. Key Architectural Decisions & Security Hardening

- **SQLAlchemy Identity Map Concurrency Fix:** Under PostgreSQL `READ COMMITTED`, waiting transactions receive updated committed column values on `SELECT ... FOR UPDATE`, but SQLAlchemy's Session Identity Map keeps stale pre-lock attributes unless `.execution_options(populate_existing=True)` is specified. All locking queries in `sale_service.py`, `inventory_service.py`, `counter_service.py`, `purchase_service.py`, and `return_service.py` set `populate_existing=True`.
- **Same-Origin CSRF Guard for Cookie Auth (`backend/app/main.py`):** State-changing requests authenticated via `HttpOnly` cookie (including multipart uploads such as CSV/XLSX preview imports) enforce trusted `Origin`/`Referer` matching against configured `CORS_ORIGINS`.
- **Backend RBAC Field Masking:** `purchasePrice`, `unitCost`, `grossProfit`, and `costValue` are stripped (`null`) for `employee` accounts across product, inventory, transaction, return, dashboard, and export responses.
- **Row-Level Security Lockdown:** Migrations `0003` and `0004` enable RLS and revoke `anon`/`authenticated` grants across all 7 newly created Day 3 tables inside the same migration transaction.
- **PostgreSQL Test Isolation Guard (`backend/tests/pg_isolation.py`):** Supavisor Session Pooler silently ignores `options=-csearch_path=...` connection startup options. Isolated PostgreSQL tests enforce a `tmp_*` schema naming rule, bind `SET search_path TO "<tmp_schema>"` on every SQLAlchemy `connect` event, and assert `current_schema() == <tmp_schema>` before DDL/DML, while `conftest.py` aborts if `DATABASE_URL` is ever not `:memory:` SQLite.
- **Demo & Test Data Isolation Boundaries:**
  - `sales.is_demo` (`Boolean`) and `sales.bill_type = 'LEGACY_DEMO'` distinguish seeded demo and admin-marked verification checkouts from actual business sales. `GET /api/dashboard/{summary,revenue,categories,top-products}`, `GET /api/sales`, `GET /api/returns`, and `GET /api/import-export/export/sales` all accept `excludeDemo=true` (exposed via **"Actual business only"** UI toggles on Dashboard & Transactions and `IsDemo` in sales exports) so Day 4 ML pipelines and shop KPIs can exclude non-production sales cleanly.
  - **Important Limitation — Purchases & Inventory Adjustments Are Not Isolated:** `suppliers`, `purchases`, and `POST /api/inventory/adjust` do not have `is_demo` isolation; confirming a purchase or running a manual stock adjustment in the live database directly mutates shelf `stock_quantity`, recalculates Weighted Average Cost, and logs `is_demo = False` stock movements.

---

## 3. Non-Goals & Deferred Scope

- **AI/ML Models (`AiIntelligencePage`):** Preserved explicitly labeled as heuristic/simulated forecasts; real ML pipelines remain scheduled for Day 4.
- **Physical Hardware Drivers:** ESC/POS direct USB serial/raw printer drivers and direct webcam OCR are not implemented; browser `@media print`, `jsPDF` downloads, and USB HID keyboard-wedge capture are coded in software and require physical device testing before hardware sign-off.
- **Tax & Legal Compliance Disclaimer:** Calculation helpers implement configurable HSN, inclusive/exclusive math, and CGST/SGST/IGST splits for retail shop convenience; store owners remain responsible for statutory GST verification with an accountant/CA.

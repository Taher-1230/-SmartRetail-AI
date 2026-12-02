# SmartRetail AI — Day 3 Verification & Test Report

**Branch:** `feature/day3-retail-operations`  
**Database Target:** Live Supabase PostgreSQL (Session Pooler, TLS/SSL `sslmode=require`) + Isolated `tmp_*` PostgreSQL Schemas  
**Report Policy:** Strictly reflects observed tool executions against the current Day 3 codebase. Physical hardware tests (thermal/barcode printers, physical USB scanner) and interactive Chrome DevTools verification are reported transparently without overstatement.

---

## 1. Pre-Migration Backup Recoverability & Public Schema Audit

### Isolated PostgreSQL Backup Restoration Test (`pg_backup_restore_test.py`)
Executed against a throwaway schema (`tmp_restore_*`, dropped on exit):
- `ISOLATED_BACKUP_RESTORE_PASS=True`
- Restored counts verified from `day2_backup_snapshot.json`:
  - `users`: `1` (restored from `users_meta` with recovery placeholder email/password)
  - `categories`: `6` (exact IDs, names, descriptions)
  - `products`: `32` (exact IDs, SKUs, barcodes, prices, stock, thresholds; display columns `brand`/`colour`/`size` used documented placeholders because the summary snapshot omitted them)
  - `sales`: `128` (exact IDs, invoice numbers, totals, gross profit, timestamps; fallback cashier/payment metadata used because summary snapshot omitted them)
- **Disclosed Backup Snapshot Gap:** `day2_backup_snapshot.json` recorded `sale_items_count = 297` and `stock_movements_count = 29` as summary integrity counts only without full line-item arrays or `users.password_hash`. Therefore, Supabase automated daily backups / `pg_dump` snapshots remain necessary for full point-in-time relational disaster recovery.

### PostgreSQL Test Isolation Leak Investigation & Public Schema Cleanup
- **Root Cause Identified:** Supavisor Session Pooler silently ignores PostgreSQL startup query options (`options=-csearch_path=...`). During an initial E2E scratch test, a test engine using startup `options` connected to `public` instead of its `tmp_*` schema.
- **Structural Remediation Implemented:**
  - Added [`backend/tests/pg_isolation.py`](../backend/tests/pg_isolation.py): validates strict `tmp_*` schema naming (rejects `public` or non-`tmp_` names), binds `SET search_path TO "<tmp_schema>"` on every SQLAlchemy DBAPI `connect` event, and enforces `assert_isolated_schema_active()` (`SELECT current_schema()`) before DDL or DML.
  - Added [`backend/tests/test_pg_isolation_guard.py`](../backend/tests/test_pg_isolation_guard.py) and hardened [`backend/tests/conftest.py`](../backend/tests/conftest.py) so Pytest refuses to execute if `DATABASE_URL` is ever not `sqlite+pysqlite:///:memory:`.
- **Verified `public` Schema Integrity (`audit_public_vs_backup.py`):**
  - `USERS_EXACT_MATCH=True (1)`, `CATEGORIES_EXACT_MATCH=True (6)`, `PRODUCTS_EXACT_MATCH=True (32)`, `SALES_EXACT_MATCH=True (128)`, `SALE_ITEMS_COUNT_MATCH=True (297)`, `MOVEMENTS_COUNT_MATCH=True (29)`, `PG_LEAK_RESIDUE={'users': 0, 'products': 0, 'suppliers': 0}`, `DOCUMENT_COUNTERS=[]`, `SUPPLIERS_COUNT=1` (user's live supplier preserved), `PURCHASES_COUNT=0`, `RETURNS_COUNT=0`.
  - `store_settings`: `singleton_key=1`, `store_name='Janta Creation'`, `is_gst_registered=False`, `gstin=None`, blank unverified contact/policy fields preserved (`unverified_blank=True`).

---

## 2. Database Migration, Concurrency & E2E PostgreSQL Verification

- **Live Supabase Alembic State:** `0004_day3_p1_operations` (`CLIENT_SSL_IN_USE=True`, `sslmode=require`), RLS enabled on all `14` `public` tables, `0` grants on `anon` and `authenticated`.
- **Isolated Schema Concurrency & Lifecycle Checks (`tmp_*` PostgreSQL schemas):**
  - `0003` & `0004` clean upgrades from empty schema (`PG_P0_ALEMBIC_UPGRADE_PASS=True`, `PG_P1_ALEMBIC_HEAD_PASS=True`).
  - Parallel `JC_BARCODE` (`JC-100001..0004`) and `INVOICE` (`JC-20261202-0001..0004`) counters with zero duplicates.
  - Concurrent Purchase confirmation race (`['OK:CONFIRMED', 'ERR:ALREADY_CONFIRMED']`) and concurrent Sales Return race (`['ERR:EXCESSIVE_RETURN', 'OK:RET-20261202-0001']`).
  - Complete PostgreSQL E2E Purchase → WAC (`500.00 -> 560.00`) → Multi-Item Proportional Discount GST Sale (`100.00` split `74.07 + 25.93`) → QA Verification Bill (`is_demo=True`) → Partial `RESELLABLE` + `DAMAGED` Return (`RETURN_RESTOCK` & `RETURN_DAMAGED` with `quantity_change=0`) → Net Revenue (`962.96`) & Net Gross Profit (`102.96`) with `exclude_demo=True` (`PG_E2E_WORKFLOW_PASS=True`).

---

## 3. Demo/Test Isolation Scope (Business Reporting & ML Training)

- **Isolated & Excludable (`Sales` & `SalesReturns`):**
  - `sales.is_demo` and `sales.bill_type = 'LEGACY_DEMO'` distinguish seeded demo records and admin-flagged POS test bills from real shop transactions.
  - `GET /api/dashboard/{summary,revenue,categories,top-products}`, `GET /api/sales`, `GET /api/returns`, and `GET /api/import-export/export/sales` all accept `excludeDemo=true` (controlled in the UI via **"Actual business only"** toggles; sales CSV/XLSX exports include an `IsDemo` column).
  - Caveat: marking a live POS sale as a verification/test bill still deducts real `products.stock_quantity` unless reversed via return or executed in an isolated test environment.
- **Not Isolated (`Suppliers`, `Purchases`, `POST /api/inventory/adjust`):**
  - `suppliers`, `purchases`, and `POST /api/inventory/adjust` do **not** have `is_demo` isolation flags. Any purchase confirmation or inventory adjustment executed against `public` directly updates live shelf quantities, Weighted Average Cost, and `stock_movements` (`is_demo = False`).

---

## 4. Automated Test Suites, Lint & Production Build

| Suite / Check | Command | Result |
| --- | --- | --- |
| **Backend Pytest** | `backend\.venv\Scripts\python.exe -m pytest backend\tests -c backend\pytest.ini -v` | **18 passed**, 0 failed |
| **Frontend Lint** | `npm --prefix frontend run lint` | **0 warnings, 0 errors** (68 files) |
| **Frontend TypeCheck** | `.\frontend\node_modules\.bin\tsc.cmd -b frontend\tsconfig.json` | **Passed (exit 0)** |
| **Frontend Unit + E2E (Mocked HTTP)** | `npm --prefix frontend test` | **13 passed** (`services.test.ts` 10 + `app-e2e.test.tsx` 3) |
| **Frontend Production Build** | `npm --prefix frontend run build` | **Passed** (`3294` modules) |

---

## 5. Live HTTP & Manual Browser Verification Status

- **Live HTTP Servers (`http://127.0.0.1:8000` & `http://localhost:5173/`):** Verified `/health` (`200 {"status":"ok","database":"connected"}`), `/api/docs` (`200`), `/openapi.json` (`32` paths), CORS preflight (`200`), unauthenticated `/api/store-settings` (`401`), and Vite index (`200`).
- **Chrome DevTools MCP:** Unavailable in this environment (`ENOENT ... DevToolsActivePort`).
- **Manual Browser Verification Results:** **PENDING (Deferred to Day 5 Final Acceptance Testing).** Interactive Chrome click-through across Settings customization, Code 128 label print previews, supplier/purchase UI flows, POS USB scanner bursts, PDF download inspection, and UI sales returns was not completed in the browser and is **not** marked passed; `1` supplier was recorded in live Supabase while Day 2 demo catalog/sales (`32` / `128`), `purchases` (`0`), `sales_returns` (`0`), and `store_settings` remained unmodified.

---

## 6. Known Limitations & Deployment Prerequisites

- **Separate Development & Production Databases Required Before Shop Go-Live:** Development and verification currently share the configured Supabase PostgreSQL instance (`public` schema). Provision a dedicated production database and keep separate staging/development credentials before actual **Janta Creation** retail counter deployment.
- **Test Purchases & Inventory Adjustments Are Not Isolated:** Unlike sales (`isDemo` / `LEGACY_DEMO`), `suppliers`, `purchases`, and `POST /api/inventory/adjust` lack `is_demo` scoping and directly mutate live shelf `stock_quantity` and Weighted Average Cost (`is_demo = False`).
- **Partial JSON Backup Restoration Scope:** The pre-migration `day2_backup_snapshot.json` restored `users_meta` (`1`), `categories` (`6`), `products` (`32`), and `sales` (`128`) headers inside an isolated `tmp_restore_*` PostgreSQL schema, but omitted `sale_items` (`297`) rows, `stock_movements` (`29`) rows, credentials, and optional product/sale columns; automated Supabase daily backups / `pg_dump` are required for full recovery.
- **Physical Hardware Not Verified:** No physical USB barcode scanner or 58mm/80mm/40×25mm thermal printer was connected in this session; scanner capture and print sheets rely on browser/OS HID and `@media print` support.
- **Statutory GST Disclaimer:** HSN/CGST/SGST/IGST math and `Ordinary Retail Bill` vs `Tax Invoice` headers are configurable billing tools only and do not constitute legal or CA tax compliance verification.
- **Simulated AI Analytics:** `AiIntelligencePage` remains heuristic/simulated until Day 4 ML implementation.

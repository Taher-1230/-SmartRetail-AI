# SmartRetail — Day 5 Offline SQLite Migration Plan

**Status:** Planning Blueprint Only (Day 4 preserves Supabase PostgreSQL without altering live database tables or data)  
**Target:** Seamless offline-first SQLite persistence inside `%LOCALAPPDATA%\SmartRetail\app\data\smartretail.db` for **Janta Creation**.

---

## 1. Why Defer Full Migration to Day 5?

Day 4 establishes the Windows desktop runtime, packaging pipeline, loopback security model, and separated `%LOCALAPPDATA%\SmartRetail\{dev|test|app}\data\` directories. Moving directly from PostgreSQL to SQLite introduces concurrency, type-precision, constraint, and Alembic migration nuances across transactional billing, Weighted Average Cost updates, document counters, and partial sales returns. Keeping Day 5 dedicated to the storage engine ensures full transactional parity with zero financial drift.

---

## 2. Database Engine & Concurrency Configuration (SQLite)

### 2.1 Mandatory Connection Pragmas
On every SQLAlchemy SQLite DBAPI `connect` event (`backend/app/database.py` already enables `PRAGMA foreign_keys = ON`):
```sql
PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;
PRAGMA synchronous = FULL;         -- Or NORMAL if UPS battery-backed; FULL recommended for counter billing crash safety
PRAGMA busy_timeout = 5000;        -- Wait up to 5s before raising SQLITE_BUSY
PRAGMA temp_store = MEMORY;
```

### 2.2 Transaction Locking (`BEGIN IMMEDIATE`)
PostgreSQL code currently uses `SELECT ... FOR UPDATE` with `.execution_options(populate_existing=True)` inside `sale_service.py`, `inventory_service.py`, `counter_service.py`, `purchase_service.py`, and `return_service.py` (currently gated by `if dialect == "postgresql":`).
- **SQLite limitation:** SQLite has no row-level `FOR UPDATE` locking. A standard deferred `BEGIN` starts as a read lock and attempts to upgrade to a write lock upon the first `INSERT`/`UPDATE`, which immediately throws `OperationalError: database is locked` (`SQLITE_BUSY` snapshot conflict) under concurrent requests without honoring `busy_timeout`.
- **Day 5 Requirement:** Replace deferred writes in SQLite transactions with explicit **`BEGIN IMMEDIATE`** at write-transaction start (`connection.exec_driver_sql("BEGIN IMMEDIATE")` or a shared `begin_write_transaction(db)` helper) for:
  1. `sale_service.create_sale()` — idempotency insert + stock check/deduction + invoice counter + sale insert + stock movements.
  2. `counter_service.next_sequence()` — `JC_BARCODE`, `INVOICE`, `PURCHASE`, `RETURN` sequences.
  3. `purchase_service.confirm_purchase()` — status lock (`DRAFT` -> `RECEIVED`), stock increment, Weighted Average Cost update.
  4. `return_service.create_return()` — idempotency + already-returned qty check + conditional restock/damaged audit.
  5. `inventory_service.adjust_stock()` & `import_export_service.confirm_import()`.
- Also configure Python/Uvicorn desktop worker count strictly to **1 worker process** with serialized write-lock acquisition in SQLite (`BEGIN IMMEDIATE` + `busy_timeout`), preventing multi-process `WAL` lock contention on single-PC shop counters.

---

## 3. Atomic Document Counters (`document_counters`)

Current `counter_service.py` uses PostgreSQL `INSERT ... ON CONFLICT DO UPDATE` (`from sqlalchemy.dialects.postgresql import insert as pg_insert`).
- **Day 5 Change:** Replace PostgreSQL-only `pg_insert` with dialect-neutral `sqlalchemy.dialects.sqlite.insert` / SQLAlchemy `func` or an explicit `BEGIN IMMEDIATE` upsert flow (`UPDATE document_counters SET current_value = current_value + 1 WHERE counter_key = :k RETURNING current_value`, falling back to `INSERT OR IGNORE` + retry/update inside the same `IMMEDIATE` transaction). SQLite 3.35+ supports `INSERT ... ON CONFLICT DO UPDATE ... RETURNING`, which works across SQLite and PostgreSQL when invoked cleanly via SQLAlchemy Core.

---

## 4. Monetary Precision Evaluation: Integer Minor Units vs `NUMERIC` / Text Decimal

This is the single highest-risk financial compatibility area when moving from PostgreSQL `NUMERIC(12, 2)` to SQLite.

### How SQLite Handles Types Differently
- PostgreSQL stores `NUMERIC(12, 2)` as exact fixed-point base-10 decimals and returns Python `decimal.Decimal` natively via `psycopg`.
- **SQLite has dynamic typing with `NUMERIC` affinity:** if a value passed through SQL/expressions produces a non-integer or `REAL`, SQLite stores IEEE-754 **64-bit floating-point** (`0.1 + 0.2 = 0.30000000000000004`), and `SUM(...)` in SQLite evaluates in floating-point if any operand is float, creating 1-paise rounding drift on GST splits, invoice discounts, and return-adjusted gross profit.

### Option Comparison

| Approach | Accuracy & Arithmetic | SQL Aggregations (`SUM`) | Schema / Refactor Effort | Verdict |
| --- | --- | --- | --- | --- |
| **A. Native `NUMERIC` affinity** | Vulnerable to accidental float conversion (`REAL` storage) in SQLite arithmetic or Python driver adapters | `SUM()` can drift into IEEE-754 floats | Minimal schema change | **Rejected** (unsafe for GST/profit audits) |
| **B. Exact String-Encoded Decimals (`TEXT` + SQLAlchemy `TypeDecorator`)** | Exact in Python (`Decimal("1234.50")`), deterministic | **Cannot reliably `SUM()` or range-filter (`>`/`<`) numerically in SQL** without custom functions or string padding bugs | Low–medium | Good for snapshot metadata; **poor for SQL reporting/dashboard sums** |
| **C. Integer Minor Units (`INTEGER` paise = `₹ x 100`) + Scaled Micro-Paise for Unit Cost (`INTEGER` = `₹ x 10,000` or explicit scale)** | **100% exact integer math in both SQLite and Python**; zero float drift; fast B-tree indexing; trivial SQLite `CHECK (amount_paise >= 0)` | Exact `SUM(total_amount_paise)` in SQLite `INTEGER` (`64-bit signed`, handles up to `₹9.22 × 10^14`!) | Medium: requires boundary conversion (`Decimal <-> paise`) or TypeDecorator / migration | **Recommended Primary Standard** |

### Specific Handling of Weighted Average Cost (WAC) Under Integer Minor Units
Currently `purchase_service.py` computes `q2(((old_cost * old_qty) + (unit_cost * qty_received)) / (old_qty + qty_received))` to 2 decimal places (`NUMERIC(12, 2)`).
- If storing `purchase_price` in whole paise (`x100`), integer division rounds each confirmation to 1 paise (`₹0.01`), matching current `q2` rounding (`ROUND_HALF_UP`).
- If sub-paise WAC precision is desired later (to prevent drift over many tiny partial restocks), store `purchase_price_paise_e2` (`1/100th paise`, i.e., `x10,000` scale, or keep `NUMERIC` converted cleanly in Python) while line totals, GST amounts (`cgst`, `sgst`, `igst`), discounts, tendered cash, and return refunds remain **strict `INTEGER` paise (`x100`)**.
- **Recommendation for Day 5:** Standardize all monetary columns in the offline SQLite schema on **`INTEGER` paise (`x100`)** via a tested SQLAlchemy `TypeDecorator` (`PaiseDecimal` mapping `Decimal("1499.50") <-> int(149950)` using `ROUND_HALF_UP` at the Python boundary, while keeping raw `INTEGER` inside SQLite for exact `SUM()` and `CHECK` invariants), or explicit `*_paise` columns paired with API-level `Decimal` serialization so frontend contracts remain unchanged.

---

## 5. Schema Constraints, Partial Indexes & Alembic Migrations

Existing migrations `0002`, `0003`, and `0004` contain `if bind.dialect.name == "postgresql":` guards that currently skip:
- RLS policies & Supabase `anon`/`authenticated` grants (not applicable to local file SQLite; keep PostgreSQL-gated).
- `CHECK` constraints (`singleton_key = 1`, `stock_quantity >= 0`, `tax_rate >= 0 AND tax_rate <= 28`, `discount_amount >= 0`, etc.). **Action:** SQLite 3.x supports `CHECK` constraints in `CREATE TABLE` and via Alembic batch mode! Enable all non-RLS `CHECK` constraints cleanly for SQLite too.
- Partial unique indexes (`CREATE UNIQUE INDEX uq_products_barcode_active ON products(barcode) WHERE barcode IS NOT NULL AND is_active = true`, `uq_sales_idempotency_key`, `uq_sales_returns_idempotency_key`). **Action:** SQLite supports partial unique indexes (`CREATE UNIQUE INDEX ... WHERE ...`) since SQLite 3.8.0; test and register them explicitly in Alembic for both dialects (`is_active = 1` / `TRUE`).
- **Alembic Batch Mode:** Enable `render_as_batch=True` in `backend/alembic/env.py` whenever `url.drivername.startswith("sqlite")` so `ALTER TABLE` schema changes execute safely via table copy-and-swap inside Alembic.
- **Packaged Auto-Migration on Startup:** Package `backend/alembic` + `alembic.ini` inside `smartretail-backend.spec` (`datas`) and run `alembic upgrade head` programmatically on desktop startup only after taking an automatic pre-migration copy of `smartretail.db` into `%LOCALAPPDATA%\SmartRetail\app\backups\`.

---

## 6. Crash Recovery, Backup & Restore Architecture

1. **Automated Pre-Migration & Scheduled Backups:** Use Python `sqlite3.Connection.backup()` (online hot backup API that works safely even with active `WAL` readers without corrupting `-wal`/`-shm` sidecars) rather than plain `shutil.copyfile()`.
2. **Integrity Verification:** Run `PRAGMA integrity_check;` on boot and after backup restoration before opening POS billing.
3. **Export/Restore UI:** Add one-click encrypted/verified `.db` backup export + restore verification inside Electron `SettingsPage` storing snapshots in `%LOCALAPPDATA%\SmartRetail\app\backups\`.
4. **PostgreSQL -> SQLite Seed/Import Tool:** Provide an explicit one-time migration CLI (`scripts/export_pg_to_sqlite.py`) so Janta Creation can transfer its initial catalog, store settings, and admin user from Supabase to local SQLite cleanly, skipping `LEGACY_DEMO` rows unless opted in.

---

## 7. Day 5 Verification Checklist (Future Execution)

- [ ] Dual-dialect Pytest suite passing against **both** SQLite file WAL (`BEGIN IMMEDIATE`) and PostgreSQL isolated `tmp_*` schemas.
- [ ] Concurrent multi-threaded checkout, barcode counter, purchase confirmation, and over-return race tests passing under SQLite `WAL` + `busy_timeout`.
- [ ] Pre-migration hot backup + simulated crash recovery test + `PRAGMA integrity_check`.
- [ ] Exact paise-by-paise GST, discount remainder, WAC, and return-netted profit parity verification between PostgreSQL and SQLite datasets.

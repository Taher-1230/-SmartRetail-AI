# SmartRetail AI — Relational Database Schema (Through Day 6)

**Database Engine:** PostgreSQL (Supabase Session Pooler, TLS/SSL `sslmode=require`)  
**ORM & Migrations:** SQLAlchemy 2.x + Alembic (`0001_initial_schema` → `0002_enable_rls_lockdown` → `0003_day3_p0_core_billing` → `0004_day3_p1_operations`)  
**Monetary Precision:** Fixed-precision `NUMERIC(12, 2)` (`Decimal`) on every monetary column; tax rates use `NUMERIC(5, 2)`.  
**Security:** PostgreSQL Row Level Security (RLS) is enabled across all 14 `public` tables, and `anon`/`authenticated` Supabase Data API table privileges are revoked.

---

## Day 6 schema

| Revision | Additions |
| --- | --- |
| `0006_day6_finance` | Customer directory and credit defaults. Journal headers and paired postings, operation-scoped idempotency results, tender records, allocations, and administrator reconciliation revisions. Sales gain customer snapshot columns. |
| `0007_day6_receivables` | Invoice due dates and credit approvals, exact WAC and rounded line COGS snapshots, split and credit payment labels, and return receivable reductions. |
| `0008_day6_payables` | Confirmed purchase finance markers and due dates. Legacy confirmations have unknown settlement status until verified. |
| `0009_day6_cash_expenses` | Cash register sessions, journal links to cash sessions and historical corrections, expense categories, and expense reversals. |
| `0010_day6_pricing` | Product MRP and wholesale thresholds, quantity tiers, employee discount limits and immutable invoice pricing snapshots. |
| `0011_day6_wedding_orders` | Order terms and items, advance payment links, order events, unique final invoice references and applied advance snapshots. |

`journal_postings` uses one amount for its debit and credit account. A header must be sealed with at least one posting. Its source identity and reversal links are unique. A deferred foreign key ties the complete postings to the header at commit. Triggers protect posted finance, confirmed purchases, sale and return economics, closed registers, and order histories.

Stock reservations count confirmed and ready order lines. Quotes, completed orders, and cancelled orders are outside that calculation. Checkout and reservation confirmation hold stable product locks inside the financial transaction.

## 1. Entity-Relationship Diagram

```mermaid
erDiagram
    USERS ||--o{ SALES : "processes (cashier_id)"
    USERS ||--o{ STOCK_MOVEMENTS : "records (actor_id)"
    USERS ||--o{ STORE_SETTINGS : "updates (updated_by_id)"
    USERS ||--o{ PURCHASES : "creates/confirms"
    USERS ||--o{ SALES_RETURNS : "processes (processed_by_id)"
    CATEGORIES ||--o{ PRODUCTS : "classifies (category_id)"
    SUPPLIERS ||--o{ PURCHASES : "supplies (supplier_id)"
    PURCHASES ||--|{ PURCHASE_ITEMS : "contains (purchase_id)"
    PURCHASES ||--o{ STOCK_MOVEMENTS : "credits (purchase_id)"
    PRODUCTS ||--o{ SALE_ITEMS : "referenced_in (product_id)"
    PRODUCTS ||--o{ PURCHASE_ITEMS : "received_as (product_id)"
    PRODUCTS ||--o{ RETURN_ITEMS : "returned_as (product_id)"
    PRODUCTS ||--o{ STOCK_MOVEMENTS : "tracked_in (product_id)"
    SALES ||--|{ SALE_ITEMS : "contains (sale_id)"
    SALES ||--o{ SALES_RETURNS : "reverses (sale_id)"
    SALES ||--o{ STOCK_MOVEMENTS : "triggers (sale_id)"
    SALES_RETURNS ||--|{ RETURN_ITEMS : "contains (return_id)"
    SALES_RETURNS ||--o{ STOCK_MOVEMENTS : "logs (return_id)"
    SALE_ITEMS ||--o{ RETURN_ITEMS : "links (sale_item_id)"

    STORE_SETTINGS {
        uuid id PK
        int singleton_key UK "CHECK = 1"
        string store_name "Janta Creation"
        boolean is_gst_registered "DEFAULT FALSE"
        string gstin
        string invoice_prefix "JC"
        string tax_pricing_mode "EXCLUSIVE | INCLUSIVE"
        numeric default_tax_rate
        string default_printer_format "A4 | 80MM | 58MM"
        timestamptz updated_at
    }

    DOCUMENT_COUNTERS {
        string counter_key PK "JC_BARCODE, INVOICE_*, PURCHASE_*, RETURN_*"
        int last_value
        timestamptz updated_at
    }

    SUPPLIERS {
        uuid id PK
        string name UK
        string contact_person
        string phone
        string email
        string address
        string gstin
        boolean is_active
        timestamptz created_at
    }

    PURCHASES {
        uuid id PK
        string purchase_ref UK
        uuid supplier_id FK
        string supplier_invoice_number
        date purchase_date
        string status "DRAFT | CONFIRMED"
        numeric subtotal
        numeric tax_amount
        numeric total_amount
        timestamptz confirmed_at
    }

    PURCHASE_ITEMS {
        uuid id PK
        uuid purchase_id FK
        uuid product_id FK
        int quantity_received
        numeric unit_purchase_cost
        numeric tax_rate
        numeric tax_amount
        numeric line_total
    }

    SALES_RETURNS {
        uuid id PK
        string return_number UK
        uuid sale_id FK
        uuid processed_by_id FK
        string idempotency_key UK
        string refund_method "Cash | UPI | Card"
        numeric subtotal_refund
        numeric tax_refund
        numeric total_refund
        numeric profit_reversal
        timestamptz created_at
    }

    RETURN_ITEMS {
        uuid id PK
        uuid return_id FK
        uuid sale_item_id FK
        uuid product_id FK
        int quantity
        string condition "RESELLABLE | DAMAGED"
        numeric net_refund_amount
        numeric tax_refund_amount
        numeric line_refund_total
    }
```

---

## 2. Core & Day 3 Table Specifications

### `store_settings` *(Day 3 — Migration `0003`)*
- Enforces single-row store configuration at the PostgreSQL level via `singleton_key = 1` (`UNIQUE` + `CHECK`).
- Initialized for **Janta Creation** with `is_gst_registered = FALSE`, `invoice_prefix = 'JC'`, `default_tax_rate = 0.00`, and blank unverified owner, address, phone, email, GSTIN, footer, and return policy values.

### `document_counters` *(Day 3 — Migration `0003`)*
- Stores monotonic atomic counters keyed by `counter_key` (`PRIMARY KEY`, `last_value >= 0`).
- Locked with `SELECT ... FOR UPDATE` + SQLAlchemy `populate_existing=True` for concurrent-safe generation of internal barcodes (`JC_BARCODE` -> `JC-100001+`), invoices (`JC-YYYYMMDD-NNNN`), purchase references (`PO-YYYYMMDD-NNNN`), and return numbers (`RET-YYYYMMDD-NNNN`).

### `products` *(Extended in Migration `0003`)*
- Core fields: `id`, `name`, `sku` (unique), `barcode` (unique), `category_id` (`FK -> categories.id ON DELETE RESTRICT`), `brand`, `colour`, `size`, `purchase_price (> 0)`, `selling_price (>= purchase_price)`, `stock_quantity (>= 0)`, `reorder_threshold (>= 0)`, `is_active`, `is_demo`.
- Day 3 extensions:
  - `barcode_source`: `'INTERNAL' | 'MANUFACTURER'` (existing SKUs preserved as `'MANUFACTURER'`)
  - `hsn_code`: `VARCHAR(16)` nullable
  - `tax_rate`: `NUMERIC(5, 2)` (`0 <= tax_rate <= 28`)
  - `tax_mode_override`: `NULL | 'EXCLUSIVE' | 'INCLUSIVE'`
  - `image_url`: `VARCHAR(500)` nullable (validated http/https or safe local path)

### `sales` & `sale_items` *(Extended in Migration `0003`)*
- **`sales` Day 3 columns:** `bill_type` (`'TAX_INVOICE' | 'RETAIL_BILL' | 'LEGACY_DEMO'`), `discount_mode` (`'AMOUNT' | 'PERCENT'`), `extra_discount_input`, `taxable_amount`, `cgst_amount`, `sgst_amount`, `igst_amount`, `tax_supply_type` (`'INTRA_STATE' | 'INTER_STATE'`), `tax_pricing_mode_snapshot`, `cash_received`, `change_returned`, plus nullable store snapshots (`store_name_snapshot`, `store_owner_snapshot`, `store_address_snapshot`, `store_city_snapshot`, `store_phone_snapshot`, `store_email_snapshot`, `store_gstin_snapshot`, `store_gst_registered_snapshot`, `invoice_footer_snapshot`, `return_policy_snapshot`, `store_logo_snapshot`, `currency_symbol_snapshot`).
- **`sale_items` Day 3 columns:** `barcode_snapshot`, `hsn_code_snapshot`, `extra_discount_allocated`, `tax_rate_snapshot`, `tax_mode_snapshot`, `taxable_value`, `tax_amount`, `cgst_amount`, `sgst_amount`, `igst_amount`.
- **Legacy Preservation Guarantee:** All 128 pre-existing Day 2 seeded sales keep `bill_type = 'LEGACY_DEMO'` and `NULL` store snapshots without fabricated tax/store details.

### `suppliers`, `purchases`, `purchase_items` *(Day 3 — Migration `0004`)*
- `suppliers`: unique `name`, optional `gstin`, `contact_person`, `phone`, `email`, `address`, `is_active`.
- `purchases`: unique `purchase_ref`, `supplier_id` (`ON DELETE RESTRICT`), partial unique index preventing duplicate non-empty `(supplier_id, lower(supplier_invoice_number))`, `status IN ('DRAFT', 'CONFIRMED')`, `subtotal`, `tax_amount`, `total_amount`.
- `purchase_items`: `purchase_id` (`ON DELETE CASCADE`), `product_id` (`ON DELETE RESTRICT`), `quantity_received > 0`, `unit_purchase_cost > 0`, `tax_rate (0..28)`, `tax_amount`, `line_total`.

### `sales_returns` & `return_items` *(Day 3 — Migration `0004`)*
- `sales_returns`: unique `return_number`, unique `idempotency_key`, `sale_id` (`ON DELETE RESTRICT`), `processed_by_id` (`ON DELETE RESTRICT`), `refund_method IN ('Cash', 'UPI', 'Card')`, `reason`, `subtotal_refund`, `tax_refund`, `total_refund`, `profit_reversal`.
- `return_items`: `return_id` (`ON DELETE CASCADE`), `sale_item_id` (`ON DELETE RESTRICT`), `product_id` (`ON DELETE RESTRICT`), `quantity > 0`, `condition IN ('RESELLABLE', 'DAMAGED')`, `net_refund_amount`, `tax_refund_amount`, `line_refund_total`, `cost_reversal_total`.

### `stock_movements` *(Extended in Migration `0004`)*
- Allowed `movement_type` values: `'RESTOCK'`, `'ADJUSTMENT'`, `'SALE'`, `'INITIAL_SEED'`, `'PURCHASE'`, `'RETURN_RESTOCK'`, `'RETURN_DAMAGED'`.
- Linked foreign keys: `sale_id`, `purchase_id`, `return_id` (`ON DELETE SET NULL`), plus `unit_cost_snapshot`.
- Check constraint ensures `(quantity_change != 0 OR movement_type = 'RETURN_DAMAGED')` so damaged returns create audit entries without altering sellable inventory.

---

## 3. Day 5 SQLite Parity & Offline Schema Extensions *(Migration `0005`)*

- **Offline Engine:** Desktop packaged builds use embedded SQLite 3 (`WAL` mode, `PRAGMA foreign_keys = ON`, `BEGIN IMMEDIATE` write transactions); web mode preserves PostgreSQL `0001`–`0004`.
- **`users` Extensions:** `token_version` (`>= 1` CHECK, revokes prior sessions on password reset/restore), `recovery_code_hash` (Argon2id), `recovery_code_generated_at`.
- **`store_settings` Extensions:** `setup_completed`, `setup_mode` (`'PRODUCTION' | 'DEMO'`), `state_name`, `default_barcode_size` (`'40x25' | '50x25' | 'A4'`), `auto_backup_enabled`, `backup_retention_count`, `custom_backup_dir`, `last_backup_at`, `db_instance_id`.
- **`products` Precision Extension:** `purchase_price_exact` (`ExactWacCost` — 4-decimal ₹ / `INTEGER × 10,000` on SQLite) alongside `purchase_price` (`ExactMoney`).
- **SQLite Constraint & Type Integrity:** Explicit Python `Decimal` conversion of any pre-existing values to integers (`typeof(col) = 'integer'` CHECKs), 32-char hex UUID normalization, restored `stock_movements` foreign keys, partial unique index `uq_purchases_supplier_invoice_nonempty`, and post-upgrade `PRAGMA integrity_check` + `PRAGMA foreign_key_check` (`docs/SQLITE_ARCHITECTURE.md`, `docs/FINANCIAL_PRECISION.md`).

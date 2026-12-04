# SmartRetail AI — FastAPI REST API Contract (Through Day 6)

**Web Base URL:** `http://localhost:8000` (`VITE_API_BASE_URL` in `frontend/.env.example`)  
**Desktop Loopback URL:** Dynamic `http://127.0.0.1:<free_port>` protected by per-launch `X-SmartRetail-Desktop-Token` (Main ↔ FastAPI only) and `/health?nonce=...` HMAC proof (`X-SmartRetail-Desktop-Proof`).  
**Authentication:** Signed HS256 JWT (`tv` / `token_version` + `env` claims) in `HttpOnly` `SameSite=Lax` cookie (`smartretail_access_token`), backed by Windows DPAPI key storage in desktop mode.  
**CSRF Protection:** Cookie-authenticated `POST` / `PUT` / `PATCH` / `DELETE` requests validate `Origin` / `Referer` against `CORS_ORIGINS` (`backend/app/main.py`).  
**JSON Naming:** CamelCase aliases (`sellingPrice`, `taxRate`, `grossProfit`, `setupCompleted`, etc.).

---

## Day 6 business endpoints

| Route | Operation |
| --- | --- |
| `GET/POST /api/customers`, `GET/PUT /api/customers/{id}` | Search, create, read, and administer credit and profile details. |
| `GET/PUT /api/finance/settings` | Administrator credit, discount and employee operation settings. |
| `GET/POST /api/finance/reconciliation` | Administrator history and verified balances for one purchase or customer. |
| `GET /api/customers/{id}/statement`, `POST /api/customers/{id}/collections` | Date-filtered history and allocated collection receipt. |
| `POST /api/sales/pricing-preview`, `POST /api/sales` | Server prices and checkout. Checkout accepts `customerId`, `payments`, an optional credit due date, and approved price or credit reasons. |
| `POST /api/returns/{id}/refunds` | Record an eligible refund against the remaining return liability. |
| `POST /api/purchases`, `POST /api/purchases/{id}/confirm` | Receive stock and optionally record initial tenders. `settlement.status` identifies historical unknowns. |
| `GET /api/suppliers/{id}/statement`, `POST /api/suppliers/{id}/payments` | Supplier account, payment allocation and voucher data. |
| `GET /api/cash-register`, `POST /api/cash-register/open`, `POST /api/cash-register/close`, `POST /api/cash-register/movements` | Cash sessions, exact expected and actual balances, and classified movements. |
| `GET/POST /api/expense-categories`, `GET/POST /api/expenses`, `POST /api/expenses/{id}/reversals` | Categorized expense records and linked corrections. |
| `GET/PUT /api/products/{id}/pricing` | Wholesale price, minimum quantity, tiers and MRP. Saving is administrator-only. |
| `GET/POST /api/orders`, `GET /api/orders/{id}` | Search, prepare and read quotations and orders. |
| `POST /api/orders/{id}/confirm`, `/ready`, `/advances`, `/cancel`, `/invoice` | Administrator transitions, reservation, advance, refund and final invoice. |
| `GET /api/finance/report` | Administrator period income and tender flows with current balances, aging and upcoming deliveries. |

Supply an `Idempotency-Key` header on Day 6 financial mutations. Reusing a key with identical inputs resolves the existing operation. A changed request for that operation and key returns `409 IDEMPOTENCY_CONFLICT`. Invoice and purchase routes retain the existing legacy request fields. Day 6 amounts are decimal strings where represented by the new response models. Business dates use ISO calendar dates in Asia/Kolkata.

## 1. Standard Error Response (`ApiErrorResponse`)

| Status | Common Codes | Cause |
| --- | --- | --- |
| `400` | `INACTIVE_PRODUCT`, `EXCESSIVE_DISCOUNT`, `RETURN_OVER_QUANTITY`, `INVALID_IMPORT_FILE` | Business rule or file upload violation |
| `401` | `UNAUTHORIZED`, `TOKEN_EXPIRED`, `INVALID_CREDENTIALS` | Missing/expired/invalid JWT or bad password |
| `403` | `FORBIDDEN`, `CSRF_ORIGIN_MISMATCH` | Non-admin attempting restricted action or untrusted origin |
| `404` | `PRODUCT_NOT_FOUND`, `CATEGORY_NOT_FOUND`, `SUPPLIER_NOT_FOUND`, `PURCHASE_NOT_FOUND`, `SALE_NOT_FOUND` | Entity or invoice not found |
| `409` | `DUPLICATE_SKU`, `DUPLICATE_BARCODE`, `DUPLICATE_SUPPLIER`, `ALREADY_CONFIRMED`, `BELOW_COST_SELLING`, `NEGATIVE_STOCK`, `INSUFFICIENT_STOCK` | Uniqueness, state, or stock concurrency conflict |
| `422` | `VALIDATION_ERROR`, `INVALID_PRICING` | Pydantic schema or GSTIN/HSN validation failure |

---

## 2. System, Auth & Store Configuration Endpoints

- `GET /health` → `{"status": "ok", "database": "connected"}`
- `POST /api/auth/login` → Sets `HttpOnly` cookie, returns `{ "user": User, "tokenType": "bearer" }`
- `GET /api/auth/me` → Returns authenticated `User`
- `POST /api/auth/logout` → `204 No Content`, clears auth cookie
- `GET /api/users`, `POST /api/users` *(Admin Only)* → List / create team accounts
- `GET /api/store-settings` *(Authenticated)* → Returns singleton `StoreSetting`
- `PUT /api/store-settings` *(Admin Only)* → Updates singleton store settings (`storeName`, `isGstRegistered`, validated 15-char `gstin` when GST enabled, `invoicePrefix`, `taxPricingMode`, `defaultTaxRate`, `defaultPrinterFormat`, `returnPolicy`, `invoiceFooter`, `logoDataUrl`)

---

## 3. Categories & Products Endpoints

- `GET /api/categories` *(Authenticated)* / `POST /api/categories` *(Admin Only)*
- `GET /api/products` *(Authenticated)* → Query `q`, `categoryId`, `category`, `stockStatus`, `includeInactive`. (`purchasePrice` masked `null` for `employee`)
- `GET /api/products/{id}` *(Authenticated)*
- `GET /api/products/barcode/{barcode}` *(Authenticated)* → Matches exact active `barcode` or case-insensitive `sku`
- `POST /api/products/generate-barcode` *(Admin Only)* → Allocates atomic internal Code 128 barcode `{ "barcode": "JC-100001", "barcodeSource": "INTERNAL" }`
- `POST /api/products` *(Admin Only)* → Supports `barcodeSource`, `hsnCode`, `taxRate` (`0..28`), `taxModeOverride`, validated `imageUrl`
- `PATCH /api/products/{id}` *(Authenticated; price/`isActive`/tax changes require Admin)*
- `DELETE /api/products/{id}` *(Admin Only — Soft Deactivation)*

---

## 4. Inventory, Suppliers & Purchases Endpoints

- `GET /api/inventory` *(Authenticated; `costValue` masked `null` for `employee`)*
- `GET /api/inventory/low-stock` *(Authenticated)*
- `POST /api/inventory/adjust` *(Authenticated)* → Row-locked adjustment (`RESTOCK` / `ADJUSTMENT`, negative-stock rejection `409 NEGATIVE_STOCK`)
- `GET /api/inventory/movements` *(Authenticated)* → Includes `PURCHASE`, `RETURN_RESTOCK`, `RETURN_DAMAGED` movements (`unitCostSnapshot` masked for `employee`)
- `GET /api/suppliers` *(Authenticated)*
- `POST /api/suppliers`, `PATCH /api/suppliers/{id}`, `GET /api/suppliers/{id}/purchases` *(Admin Only)*
- `GET /api/purchases`, `POST /api/purchases`, `POST /api/purchases/{purchase_id}/confirm` *(Admin Only)* → Confirms draft atomically with `SELECT ... FOR UPDATE`, updates Weighted Average Cost (WAC), and enforces `409 BELOW_COST_SELLING` if new unit cost exceeds selling price

---

## 5. POS Sales, Returns & Dashboard Analytics Endpoints

### `POST /api/sales` *(Authenticated)*
- Supports optional `Idempotency-Key` header, `discountMode` (`AMOUNT | PERCENT`), `extraDiscountAmount`, `taxSupplyType` (`INTRA_STATE | INTER_STATE`), and `cashReceived`.
- Uses store configuration + product HSN/tax rate + proportional remainder-safe `Decimal` discount allocation, snapshots immutable store/line metadata, deducts stock via `FOR UPDATE`, and computes `grossProfit` (returned `null` to `employee`).

### `GET /api/sales`, `GET /api/sales/{sale_id}` *(Authenticated)*
- Search, payment filter, date range filter; includes immutable snapshot fields and `billType` (`TAX_INVOICE`, `RETAIL_BILL`, `LEGACY_DEMO`). Cost/profit fields masked for `employee`.

### Sales Returns *(Day 3)*
- `GET /api/returns` *(Authenticated; `profitReversal` masked for `employee`)*
- `GET /api/returns/by-invoice/{invoice_number}` *(Authenticated)* → Returns sold vs already-returned vs remaining returnable quantities per `saleItemId`
- `POST /api/returns` *(Admin Only, `Idempotency-Key` supported)* → Row-locks sale items and products, verifies remaining returnable quantities, restocks `RESELLABLE` items, logs zero-quantity `RETURN_DAMAGED` movements for damaged returns, and records refund breakdown

### Dashboard Analytics *(Authenticated)*
- `GET /api/dashboard/summary`, `/revenue`, `/categories`, `/top-products`: Net out recorded `sales_returns` amounts and `profit_reversal`; exclude tax collected from sales revenue/profit metrics; mask `grossProfit`/`profitMarginPercent` (`null`) for `employee`.

---

## 6. CSV / XLSX Bulk Import & Export Endpoints

- `GET /api/import-export/products/template?format=csv|xlsx` *(Authenticated)*
- `POST /api/import-export/products/preview` *(Admin Only, `multipart/form-data`)* → Parses CSV/XLSX with zip-bomb decompression & row limits, validates schema, returns `validCount`, `invalidCount`, `rows[]`
- `POST /api/import-export/products/confirm` *(Admin Only)* → Inserts validated batch atomically (generating internal barcodes if opted in)
- `GET /api/import-export/export/{entity}?format=csv|xlsx`:
  - `products` & `inventory`: Accessible to authenticated users (`purchasePrice` / `costValue` masked for `employee`)
  - `sales` & `purchases`: Admin Only (`403 FORBIDDEN` for `employee`)
  - Formula-injection sanitization applied to exported spreadsheet string cells.

---

## 7. Day 5 Offline System, Onboarding, Recovery & Backup Endpoints

### System & First-Time Setup
- `GET /api/system/status` *(Unauthenticated loopback/local status)* → Returns `{ mode, activeEnvironment, databaseDialect, databaseStatus: "ready" | "needs_setup" | "recovery_required" | "unconfigured" | "maintenance", setupCompleted, hasAdmin, schemaVersion, dbPath, errorCode, message, recoveryEnabled, recoverableBackups[] }`.
- `POST /api/setup/complete` initializes store settings and the first administrator in the managed offline Real Store. It updates `db-state.json`, sets the signed session cookie, and returns `{ storeSettings, adminUser, recoveryCode, warning }`. Repeat calls return `409 SETUP_ALREADY_COMPLETED`. Other modes return `404 SETUP_UNAVAILABLE`.

### Offline Authentication Security & Recovery
- `POST /api/auth/login` → Rate-limited (`10` failures / `5 min` → `429 RATE_LIMITED`).
- `POST /api/auth/change-password` *(Authenticated)* → Verifies `currentPassword`, updates password, bumps `token_version` cleanly, re-issues fresh cookie.
- `POST /api/auth/recover-password` *(Enabled only when `SMARTRETAIL_ALLOW_LOCAL_RECOVERY=1`)* → Rate-limited (`5` failures / `15 min` → `429`), constant-shape `401` on invalid email or recovery code, revokes older sessions (`token_version += 1`), and rotates to a brand-new single-use recovery code.
- `POST /api/auth/regenerate-recovery-code` *(Admin Only)* → Verifies current email + password and rotates recovery code.

### SQLite Backups & Verification (`backend/app/routers/backups.py`)
- `GET /api/backups` *(Admin Only)* → Lists managed backup snapshots, SHA-256 verification status, record counts, and backup policy.
- `POST /api/backups` *(Admin Only)* → Creates hot Online Backup snapshot (and copies to optional `externalDir` if valid).
- `POST /api/backups/verify` *(Admin Only)* → Strictly scoped to managed backup filenames inside AppData `backups/`; verifies checksum, SQLite header, integrity, schema, and `db_instance_id`.
- `POST /api/backups/restore` requires a current administrator and `RESTORE` confirmation. It accepts a managed backup filename for the current ledger, drains active database work, and issues a fresh login requirement. A drain timeout returns `503 DRAIN_TIMEOUT`. Electron uses a Main-only backend permit and a separate maintenance CLI. See the [restore state machine](BACKUP_RESTORE_GUIDE.md).

### Business Insights *(Day 4)*
- `GET /api/insights?range=7d|30d|90d|all&excludeDemo=true|false` *(Authenticated; margins/profit masked for `employee`)* → Real SQL restock alerts, fast/slow movers, and category margins.

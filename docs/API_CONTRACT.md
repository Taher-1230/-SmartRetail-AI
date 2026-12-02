# SmartRetail AI — FastAPI REST API Contract (Through Day 3)

**Base URL:** `http://localhost:8000` (`VITE_API_BASE_URL` in `frontend/.env.example`)  
**Authentication:** Expiring HS256 JWT stored in `HttpOnly` cookie (`smartretail_access_token`) with `Authorization: Bearer <token>` support.  
**CSRF Protection:** Cookie-authenticated `POST` / `PUT` / `PATCH` / `DELETE` requests validate `Origin` / `Referer` against `CORS_ORIGINS` (`backend/app/main.py`).  
**JSON Naming:** CamelCase aliases (`sellingPrice`, `taxRate`, `grossProfit`, etc.).

---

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

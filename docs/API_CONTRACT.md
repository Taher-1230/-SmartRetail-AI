# SmartRetail AI — FastAPI REST API Contract (Day 2)

**Base URL:** `http://localhost:8000` (`VITE_API_BASE_URL` in `frontend/.env.example`)  
**Authentication:** Expiring JWT stored in an `HttpOnly` cookie (`smartretail_access_token`) with optional `Authorization: Bearer <token>` support for API clients.  
**JSON Naming:** CamelCase aliases (`sellingPrice`, `stockQuantity`, `grossProfit`, etc.).  
**Timestamps:** ISO-8601 UTC strings.

---

## 1. Standard Error Response (`ApiErrorResponse`)

```json
{
  "detail": "SKU \"SR-TB-001\" already exists.",
  "code": "DUPLICATE_SKU",
  "fieldErrors": [
    {
      "field": "sku",
      "message": "SKU \"SR-TB-001\" already exists."
    }
  ]
}
```

| Status | Common Codes | Cause |
| --- | --- | --- |
| `400` | `INACTIVE_PRODUCT`, `EXCESSIVE_DISCOUNT` | Business rule violation on request |
| `401` | `UNAUTHORIZED`, `TOKEN_EXPIRED`, `INVALID_CREDENTIALS` | Missing/expired/invalid JWT or bad password |
| `403` | `FORBIDDEN` | Authenticated `employee` attempting `admin`-only operation |
| `404` | `PRODUCT_NOT_FOUND`, `CATEGORY_NOT_FOUND`, `TRANSACTION_NOT_FOUND` | Entity ID or barcode not found |
| `409` | `DUPLICATE_SKU`, `DUPLICATE_BARCODE`, `DUPLICATE_EMAIL`, `NEGATIVE_STOCK`, `INSUFFICIENT_STOCK` | Uniqueness or stock concurrency conflict |
| `422` | `VALIDATION_ERROR`, `INVALID_PRICING` | Pydantic schema or price validation failure |

---

## 2. System & Authentication Endpoints

### `GET /health`
Returns `{ "status": "ok", "database": "connected" }` (or `"degraded"` with `"unconfigured"` / `"unreachable"`). Never exposes connection strings or credentials.

### `POST /api/auth/login`
- **Body:** `{ "email": string, "password": string }`
- **Response (`200 OK`):** Sets `HttpOnly` JWT cookie and returns `{ "user": User, "tokenType": "bearer" }`.
- **Errors:** `401 INVALID_CREDENTIALS`, `422 VALIDATION_ERROR`.

### `GET /api/auth/me`
- **Auth:** Any authenticated active user (`admin` or `employee`).
- **Response (`200 OK`):** `User` object (`id`, `name`, `email`, `role`, `isActive`, `isDemo`, `createdAt`).

### `POST /api/auth/logout`
- **Response (`204 No Content`):** Deletes the `HttpOnly` auth cookie.

---

## 3. Users & Categories Endpoints

### `GET /api/users` *(Admin Only)*
Returns `User[]` ordered by `createdAt` descending. (`403 FORBIDDEN` for `employee`).

### `POST /api/users` *(Admin Only)*
- **Body:** `{ "name": string, "email": string, "password": string (min 8), "role": "admin" | "employee" }`
- **Response (`201 Created`):** Created `User`.
- **Errors:** `403 FORBIDDEN`, `409 DUPLICATE_EMAIL`, `422 VALIDATION_ERROR`.

### `GET /api/categories` *(Authenticated)*
Returns `CategoryRecord[]` sorted alphabetically.

### `POST /api/categories` *(Admin Only)*
- **Body:** `{ "name": string, "description"?: string }`
- **Response (`201 Created`):** Created `CategoryRecord`.
- **Errors:** `403 FORBIDDEN`, `409 DUPLICATE_CATEGORY`.

---

## 4. Products Endpoints

### `GET /api/products` *(Authenticated)*
- **Query Params:** `q`, `categoryId`, `category`, `stockStatus` (`in_stock | low_stock | out_of_stock`), `includeInactive` (`boolean`, default `false`).
- **Response (`200 OK`):** `{ "items": Product[], "total": number }`.

### `GET /api/products/{id}` *(Authenticated)*
Returns single `Product` or `404 PRODUCT_NOT_FOUND`.

### `GET /api/products/barcode/{barcode}` *(Authenticated)*
Matches active products by exact `barcode` or case-insensitive `sku`. Returns `Product` or `404 PRODUCT_NOT_FOUND`.

### `POST /api/products` *(Admin Only)*
- **Body:** `name`, `sku`, `barcode`, `categoryId`, `brand`, `colour`, `size`, `purchasePrice` (`> 0`), `sellingPrice` (`>= purchasePrice`), `stockQuantity` (`>= 0`), `reorderThreshold` (`>= 0`).
- **Response (`201 Created`):** Created `Product`.
- **Errors:** `403 FORBIDDEN`, `404 CATEGORY_NOT_FOUND`, `409 DUPLICATE_SKU`, `409 DUPLICATE_BARCODE`, `422 VALIDATION_ERROR`.

### `PATCH /api/products/{id}` *(Authenticated, RBAC-scoped)*
- **Body:** Partial product fields (`name`, `sku`, `barcode`, `categoryId`, `brand`, `colour`, `size`, `purchasePrice`, `sellingPrice`, `reorderThreshold`, `isActive`).
- **RBAC Rule:** Modifying `purchasePrice`, `sellingPrice`, or `isActive` requires `admin` (`403 FORBIDDEN` for `employee`).
- **Response (`200 OK`):** Updated `Product`.

### `DELETE /api/products/{id}` *(Admin Only — Soft Deactivation)*
Sets `isActive = false` without deleting rows referenced by historical `sale_items`.
- **Response (`204 No Content`)**.

---

## 5. Inventory Endpoints

### `GET /api/inventory` *(Authenticated)*
Returns `{ "summary": InventorySummary, "items": Product[] }`.

### `GET /api/inventory/low-stock` *(Authenticated)*
Returns active `Product[]` where `stockQuantity <= reorderThreshold`.

### `POST /api/inventory/adjust` *(Authenticated)*
- **Body:** `{ "productId": UUID, "quantityChange": int (!= 0), "reason": string, "movementType"?: "RESTOCK" | "ADJUSTMENT" }`
- **Behavior:** Acquires row lock (`FOR UPDATE` on PostgreSQL), verifies `stockQuantity + quantityChange >= 0`, updates `products.stock_quantity`, and inserts a `stock_movements` row atomically.
- **Response (`201 Created`):** `{ "adjustment": InventoryAdjustment, "product": Product }`.
- **Errors:** `404 PRODUCT_NOT_FOUND`, `409 NEGATIVE_STOCK`, `422 VALIDATION_ERROR`.

### `GET /api/inventory/movements` *(Authenticated)*
Query param `limit` (`1..500`, default `100`). Returns `InventoryAdjustment[]` newest first.

---

## 6. Sales & Checkout Endpoints

### `POST /api/sales` *(Authenticated)*
- **Headers:** Optional `Idempotency-Key: <string>` (or `idempotencyKey` in body).
- **Body:**
  ```json
  {
    "customerName": "Aarav Mehta",
    "customerPhone": "+91 98201 11223",
    "paymentMethod": "UPI",
    "extraDiscountAmount": 100,
    "items": [
      { "productId": "uuid", "quantity": 2, "discountPercent": 10 }
    ]
  }
  ```
- **Server-Side Checkout Steps (Single Atomic Transaction):**
  1. Return existing `Sale` immediately if `idempotencyKey` was already processed.
  2. Lock all requested `products` rows in deterministic UUID order (`SELECT ... FOR UPDATE`).
  3. Reject inactive (`400 INACTIVE_PRODUCT`) or missing (`404`) products.
  4. Verify `stockQuantity >= quantity` (`409 INSUFFICIENT_STOCK` triggers full rollback).
  5. Compute `subtotal`, line discounts, `extraDiscountAmount` bounds (`400 EXCESSIVE_DISCOUNT`), GST (`DEFAULT_GST_RATE_PERCENT`), `totalAmount`, and `grossProfit` using `Decimal` prices from the database (ignoring any client-supplied prices).
  6. Insert `sales`, `sale_items` (with historical `unitPurchaseCost` & `unitSellingPrice` snapshots), deduct `stockQuantity`, insert `SALE` `stock_movements`, and commit.
- **Response (`201 Created`):** `Sale` object.

### `GET /api/sales` *(Authenticated)*
Query params: `q`, `paymentMethod` (`Cash | UPI | Card`), `range` (`7d | 30d | 90d | all`). Returns `{ "items": Sale[], "total": number }`.

### `GET /api/sales/{id}` *(Authenticated)*
Returns single `Sale` with `items[]` or `404 TRANSACTION_NOT_FOUND`.

---

## 7. Dashboard Analytics Endpoints

All endpoints accept `range` (`7d | 30d | 90d | all`) or optional `startDate` / `endDate` (`YYYY-MM-DD`):
- `GET /api/dashboard/summary` → `DashboardMetrics` (`totalRevenue`, `grossProfit`, `profitMarginPercent`, `totalTransactions`, `averageOrderValue`, `lowStockCount`, `outOfStockCount`, `profitNote`).
- `GET /api/dashboard/revenue` → `RevenueTrendPoint[]`.
- `GET /api/dashboard/categories` → `CategorySalesPoint[]`.
- `GET /api/dashboard/top-products?limit=5` → `TopProductPoint[]`.

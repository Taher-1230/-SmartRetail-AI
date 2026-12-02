# SmartRetail AI — Day 2 FastAPI REST API Contract

**Base URL (Versioned):** `http://localhost:8000/api/v1` (configured via `VITE_API_BASE_URL` in `frontend/.env.example`)  
**Content Type:** `application/json`  
**Date/Time Format:** ISO-8601 UTC strings (`2026-12-02T07:00:00Z`)  
**Currency:** Numeric Indian Rupees (`INR`, integer or decimal)

---

## 1. Global Conventions & Error Format

### Authentication Header (Day 2 JWT)
Protected endpoints require:
```http
Authorization: Bearer <access_token>
```

### Standard Error Response (`ApiErrorResponse`)
Every `4xx` / `5xx` error returns a consistent JSON payload matching `ApiErrorResponse` in `frontend/src/types/index.ts`:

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

| HTTP Status | Meaning | Common `code` Values |
| --- | --- | --- |
| `400` | Malformed request or domain rule violation | `INVALID_REQUEST`, `EMPTY_CART`, `NEGATIVE_DISCOUNT` |
| `401` | Missing or expired bearer token | `UNAUTHORIZED`, `TOKEN_EXPIRED` |
| `403` | Insufficient role permissions | `FORBIDDEN` |
| `404` | Resource not found | `PRODUCT_NOT_FOUND`, `TRANSACTION_NOT_FOUND` |
| `409` | Uniqueness or concurrency/stock conflict | `DUPLICATE_SKU`, `DUPLICATE_BARCODE`, `INSUFFICIENT_STOCK`, `NEGATIVE_STOCK` |
| `422` | Pydantic schema validation failure | `VALIDATION_ERROR` |
| `500` | Unhandled server error | `INTERNAL_ERROR` |

---

## 2. Authentication Endpoints

### `POST /auth/login`
Authenticates a store user and returns a JWT access token + `User` profile.

**Request Body:**
```json
{
  "email": "owner@smartretail.demo",
  "password": "********"
}
```
**Validation Rules:** Valid email format; non-empty password.

**Response (`200 OK`):**
```json
{
  "accessToken": "eyJhbGciOiJIUzI1NiIs...",
  "tokenType": "bearer",
  "user": {
    "id": "usr-001",
    "name": "Rajesh Sharma",
    "email": "owner@smartretail.demo",
    "role": "Store Owner",
    "storeId": "store-001",
    "isDemo": false
  }
}
```
**Errors:** `401 INVALID_CREDENTIALS`, `422 VALIDATION_ERROR`.

### `GET /auth/me`
Returns the currently authenticated `User` object (`200 OK` or `401 UNAUTHORIZED`).

### `POST /auth/logout`
Invalidates refresh token / active session (`204 No Content`).

---

## 3. Product Catalog Endpoints

### `GET /products`
Lists products with optional filtering.

**Query Parameters:**
- `q` (optional string): matches `name`, `sku`, `barcode`, or `brand` (case-insensitive)
- `category` (optional `ProductCategory`)
- `stockStatus` (optional `in_stock | low_stock | out_of_stock`)

**Response (`200 OK`):**
```json
{
  "items": [
    {
      "id": "prod-01",
      "name": "Skyline Hardside Cabin Trolley",
      "sku": "SR-TB-001",
      "barcode": "8901425001012",
      "category": "Travelling Bags",
      "brand": "Skybags",
      "colour": "Midnight Blue",
      "size": "55 cm (Cabin)",
      "purchasePrice": 2450,
      "sellingPrice": 3699,
      "stockQuantity": 14,
      "reorderThreshold": 6,
      "createdAt": "2026-08-29T10:00:00Z",
      "updatedAt": "2026-12-01T14:00:00Z"
    }
  ],
  "total": 32
}
```

### `GET /products/barcode/{barcode}`
Fast POS barcode/SKU lookup.
- **Response (`200 OK`):** Single `Product` object.
- **Errors:** `404 PRODUCT_NOT_FOUND`.

### `POST /products`
Creates a new `Product`.

**Request Body (`ProductInput`):**
```json
{
  "name": "Bridal Zardozi Embroidered Potli Bag",
  "sku": "SR-WM-010",
  "barcode": "8901425009999",
  "category": "Wedding Merchandise",
  "brand": "Vastra Kala",
  "colour": "Crimson Red",
  "size": "Medium",
  "purchasePrice": 480,
  "sellingPrice": 899,
  "stockQuantity": 20,
  "reorderThreshold": 8
}
```
**Validation Rules:**
- `name`: trimmed length `>= 2`
- `sku`: matches `^[A-Za-z0-9-]{3,}$`, unique (case-insensitive)
- `barcode`: matches `^[0-9]{6,}$`, unique
- `category`: one of the 6 supported `ProductCategory` enum values
- `purchasePrice > 0`, `sellingPrice >= purchasePrice`
- `stockQuantity >= 0` (integer), `reorderThreshold >= 0` (integer)

**Response (`201 Created`):** Created `Product` object.  
**Errors:** `409 DUPLICATE_SKU`, `409 DUPLICATE_BARCODE`, `422 VALIDATION_ERROR`.

### `PATCH /products/{productId}`
Updates product fields (`Partial<ProductInput>`). Enforces the same validation & uniqueness rules excluding `{productId}`.  
**Response (`200 OK`):** Updated `Product`.  
**Errors:** `404 PRODUCT_NOT_FOUND`, `409 DUPLICATE_SKU`, `409 DUPLICATE_BARCODE`, `422 VALIDATION_ERROR`.

### `DELETE /products/{productId}`
Deletes (or soft-archives) a product without mutating historical `TransactionItem` snapshots.  
**Response (`204 No Content`)**  
**Errors:** `404 PRODUCT_NOT_FOUND`.

---

## 4. Inventory Endpoints

### `GET /inventory/summary`
**Response (`200 OK`):**
```json
{
  "totalUnits": 530,
  "costValue": 482150,
  "retailValue": 784320,
  "lowStockCount": 7,
  "outOfStockCount": 3,
  "healthyStockCount": 22
}
```

### `GET /inventory/adjustments`
Returns audit history (`InventoryAdjustment[]`), newest first.

### `POST /inventory/adjustments`
Atomically adjusts stock for a single SKU inside a DB transaction (`SELECT ... FOR UPDATE`).

**Request Body:**
```json
{
  "productId": "prod-01",
  "quantityChange": 10,
  "reason": "Supplier restock received (Mumbai Distributor)"
}
```
**Validation Rules:**
- `quantityChange`: non-zero integer (`!= 0`)
- Resulting `product.stockQuantity + quantityChange >= 0` (rejects negative stock)
- `reason`: non-empty trimmed string

**Response (`201 Created`):**
```json
{
  "adjustment": {
    "id": "adj-101",
    "productId": "prod-01",
    "productName": "Skyline Hardside Cabin Trolley",
    "sku": "SR-TB-001",
    "previousQuantity": 14,
    "quantityChange": 10,
    "newQuantity": 24,
    "reason": "Supplier restock received (Mumbai Distributor)",
    "adjustedBy": "Rajesh Sharma",
    "createdAt": "2026-12-02T07:05:00Z"
  },
  "product": { "...": "Updated Product object" }
}
```
**Errors:** `404 PRODUCT_NOT_FOUND`, `409 NEGATIVE_STOCK`, `422 VALIDATION_ERROR`.

---

## 5. Point of Sale & Transactions Endpoints

### `GET /transactions`
**Query Parameters:**
- `q` (optional): matches `invoiceNumber`, `customerName`, or line item product name
- `paymentMethod` (optional): `Cash | UPI | Card`
- `range` (optional): `7d | 30d | 90d | all`

**Response (`200 OK`):** `{ "items": Transaction[], "total": number }`.

### `GET /transactions/{transactionId}`
Returns a single `Transaction` (`200 OK` or `404 TRANSACTION_NOT_FOUND`).

### `POST /transactions/checkout`
Executes an atomic POS sale inside a database transaction: locks all requested `Product` rows, verifies live stock, computes line/bill discounts and GST server-side, deducts inventory, and persists `Transaction` + `TransactionItem[]`.

**Request Body:**
```json
{
  "customerName": "Aarav Mehta",
  "customerPhone": "+91 98201 11223",
  "paymentMethod": "UPI",
  "extraDiscountAmount": 100,
  "items": [
    {
      "productId": "prod-01",
      "quantity": 2,
      "discountPercent": 10
    }
  ]
}
```
**Validation Rules:**
- `items`: non-empty array (`minItems: 1`)
- Each item: `quantity` integer `>= 1` and `<= product.stockQuantity`; `discountPercent` finite `0..50`
- `extraDiscountAmount`: finite `>= 0` and `<= subtotal - itemDiscountSum`
- `paymentMethod`: `Cash | UPI | Card`

**Response (`201 Created`):**
```json
{
  "transaction": {
    "id": "txn-0175",
    "invoiceNumber": "INV-20261202-0175",
    "createdAt": "2026-12-02T07:10:00Z",
    "customerName": "Aarav Mehta",
    "paymentMethod": "UPI",
    "items": [
      {
        "productId": "prod-01",
        "productName": "Skyline Hardside Cabin Trolley",
        "sku": "SR-TB-001",
        "category": "Travelling Bags",
        "quantity": 2,
        "unitPrice": 3699,
        "unitCost": 2450,
        "discountAmount": 740,
        "lineTotal": 6658
      }
    ],
    "subtotal": 7398,
    "discountTotal": 840,
    "taxAmount": 787,
    "totalAmount": 7345,
    "grossProfit": 1658,
    "cashierName": "Rajesh Sharma"
  },
  "updatedProducts": [ "...": "Affected Product records" ]
}
```
**Errors:** `400 EMPTY_CART`, `400 EXCESSIVE_DISCOUNT`, `404 PRODUCT_NOT_FOUND`, `409 INSUFFICIENT_STOCK`, `422 VALIDATION_ERROR`.

---

## 6. Dashboard Analytics Endpoint

### `GET /analytics/overview?range=7d|30d|90d|all`
**Response (`200 OK`):**
```json
{
  "metrics": {
    "totalRevenue": 412890,
    "grossProfit": 136420,
    "profitMarginPercent": 33.0,
    "totalTransactions": 68,
    "averageOrderValue": 6072,
    "lowStockCount": 7,
    "outOfStockCount": 3
  },
  "revenueTrend": [
    { "dateKey": "2026-12-01", "label": "01 Dec", "revenue": 14200, "profit": 4650, "transactions": 3 }
  ],
  "salesByCategory": [
    { "category": "Travelling Bags", "revenue": 142500, "unitsSold": 41 }
  ],
  "topSellingProducts": [
    {
      "productId": "prod-01",
      "productName": "Skyline Hardside Cabin Trolley",
      "sku": "SR-TB-001",
      "category": "Travelling Bags",
      "unitsSold": 15,
      "revenue": 55485
    }
  ]
}
```

---

## 7. AI Intelligence Endpoints (Days 3–4 ML Integration)

### `GET /ai/forecast?horizon=7|30`
Returns a `Forecast` payload:
```json
{
  "horizonDays": 7,
  "generatedAt": "2026-12-02T07:15:00Z",
  "isSimulated": false,
  "modelName": "LightGBM Seasonal Forecaster v1",
  "projectedRevenue": 68400,
  "points": [
    {
      "date": "2026-12-03",
      "label": "03 Dec",
      "historicalSales": null,
      "predictedSales": 9450,
      "lowerBound": 8120,
      "upperBound": 10780
    }
  ],
  "metrics": [
    {
      "name": "MAPE",
      "value": "9.8%",
      "benchmark": "Target < 15%",
      "description": "Rolling 30-day backtest Mean Absolute Percentage Error."
    }
  ]
}
```

### `GET /ai/restock-recommendations`
Returns `RestockRecommendation[]` ordered by `urgency` (`Critical`, `High`, `Moderate`) and `daysUntilStockout`.

### `GET /ai/market-basket?limit=6`
Returns `MarketBasketPair[]` generated by Apriori / FP-Growth association rule mining (`support`, `confidence`, `lift`, `coOccurrences`).

---

## 8. Store Settings & Demo Reset Endpoints

### `GET /settings` & `PUT /settings`
Reads or updates `StoreSettings` (`storeName`, `ownerName`, `gstin`, `address`, `city`, `phone`, `email`, `defaultReorderThreshold`, `gstRatePercent`).
- **Validation Rules:** `defaultReorderThreshold` integer `1..100`; `gstRatePercent` numeric `0..28`; valid email.

### `POST /demo/reset` *(Development/Demo Environment Only)*
Re-seeds the database with the baseline 32-product Indian retail dataset (`200 OK` returning `{ products, transactions, stockAdjustments, settings }`).

---

## 9. Replacing the Mock Services Without Rewriting the UI

1. **Single Data Boundary:** All UI pages (`OverviewPage`, `PointOfSalePage`, `ProductsPage`, `InventoryPage`, `TransactionsPage`, `AiIntelligencePage`, `SettingsPage`) read/mutate state exclusively via `AppContext` (`useApp()`) and service modules (`frontend/src/services/*`). Zero UI components touch `localStorage` or `mockData.ts`.
2. **Typed Environment & HTTP Client:** `frontend/.env.example` defines `VITE_API_BASE_URL` and `VITE_DATA_MODE`. `frontend/src/config/env.ts` reads these values, and `frontend/src/services/apiClient.ts` already implements typed `get/post/patch/put/delete` methods with standardized `ApiClientError` handling.
3. **Day 2 Swap Procedure:**
   - Update service functions (`productService`, `inventoryService`, `transactionService`, `analyticsService`, `aiService`, `authService`) to call `apiClient.*` when `envConfig.dataMode === 'api'` (or replace the mock implementations directly), returning `Promise<...>` responses matching the existing interfaces in `frontend/src/types/index.ts`.
   - Convert `AppContext` actions to `async` functions that call the service methods, commit the server-returned `Product` / `Transaction` / `InventoryAdjustment` records into React state, and drop `localStorage` data persistence in favor of backend state (retaining only the JWT session token if needed).
   - Because all component props, Zod schemas, and TypeScript domain interfaces (`User`, `Product`, `InventoryAdjustment`, `Transaction`, `TransactionItem`, `DashboardMetrics`, `Forecast`, `RestockRecommendation`) already match the FastAPI contract, the page JSX, tables, charts, and forms remain intact.

# SmartRetail AI — Day 1 Engineering & Interview Guide

## 1. Implemented Features (Day 1 Scope)

Day 1 delivers the complete, interactive React + TypeScript frontend powered by a single shared mock dataset persisted in browser `localStorage`.

- **Demo Authentication (`LoginPage`)**:
  - Clearly labeled client-side demo login (no real credentials or backend security claims).
  - Supports custom demo email/role selection (`Store Owner`, `Store Manager`, `POS Cashier`) and one-click persona sign-in.
- **Application Shell (`AppLayout`, `Sidebar`, `TopBar`)**:
  - Collapsible dark navy sidebar (`#0F172A`) with mobile slide-over drawer.
  - Top bar featuring global catalog search, real-time low-stock / out-of-stock notification popover, store metadata badge, and user profile menu.
- **Business Overview Dashboard (`OverviewPage`)**:
  - Working date-range filters (`7D`, `30D`, `90D`, `All`) that dynamically recompute all KPIs, charts, and rankings.
  - KPI cards: Total Revenue, Gross Profit (with margin %), Total Transactions, and Low-Stock Alerts.
  - Interactive Recharts visualizations: Revenue & Profit Trend (`LineChart`) and Sales by Category (`BarChart`).
  - Operational summaries: Top-Selling Products, Recent Transactions, and Low-Stock Alerts.
- **Point of Sale Billing (`PointOfSalePage`, `PrintableReceiptModal`)**:
  - Barcode/SKU lookup input (`Enter` to add) and live product search + category filtering.
  - Shopping cart with quantity controls, per-item percentage discount (`0–50%`), bill-level ₹ discount with validation, and GST calculation.
  - Simulated payment modes (`UPI`, `Card`, `Cash`).
  - Strict stock-overflow guard preventing checkout or increments above available stock.
  - On checkout: creates a `Transaction` record, deducts purchased quantities from `products`, clears the cart, updates Overview metrics, and opens a printable GST receipt (`window.print()`).
- **Product Management (`ProductsPage`, `ProductFormDialog`)**:
  - Search, category filter, and stock-status filter (`In Stock`, `Low Stock`, `Out of Stock`).
  - Full Add / Edit / Delete CRUD with `react-hook-form` + `zod` schema validation (unique SKU, unique numeric barcode, selling price >= purchase price, and live margin preview).
- **Inventory Management (`InventoryPage`, `StockAdjustmentDialog`)**:
  - Displays Total Available Units, Inventory Cost & Retail Valuation, Low-Stock count, and Out-of-Stock count.
  - Supports stock additions/deductions with mandatory reason and timestamped audit log (`InventoryAdjustment`).
  - Rejects fractional/negative unit inputs and blocks any adjustment that would cause negative stock.
- **Transaction History (`TransactionsPage`)**:
  - Filterable by search query (invoice/customer/product), payment method, and date range.
  - Displays revenue/profit summary and allows inspecting and reprinting any historical receipt.
- **AI Intelligence Dashboard (`AiIntelligencePage`)**:
  - Explicitly labeled as **Simulated Demo Intelligence — No Real ML Model Trained Yet**.
  - 7-day and 30-day simulated sales forecast chart (`Forecast` model) with upper/lower confidence bands.
  - Dynamic product-level restocking recommendations (`RestockRecommendation`) showing runway days, suggested reorder qty, and urgency tier.
  - Market Basket "Frequently Bought Together" pairs derived from co-occurrences in local transactions (Support, Confidence, Lift).
  - Simulated model evaluation metrics (`MAPE`, `RMSE`, `R²`, `Forecast Horizon`).
- **Settings (`SettingsPage`)**:
  - Editable store profile, GSTIN, default reorder threshold, and GST rate persisted via `AppContext`.
  - **Reset Demo Data** action with confirmation dialog restoring the initial 32-product, 90-day dataset and syncing form fields.

---

## 2. Architecture Decisions & Day 2 Integration Readiness

1. **Monorepo Organization**: Separates `frontend/`, `backend/`, `ml/`, `tests/`, and `docs/` at the root so Day 2 (FastAPI) and Days 3–4 (Python ML pipelines) plug into the same repository cleanly.
2. **Centralized Service Layer (`frontend/src/services/`)**: Presentation components do not access `localStorage` or `mockData.ts` directly. UI screens consume `AppContext` (`useApp()`) and service modules (`productService`, `inventoryService`, `transactionService`, `analyticsService`, `aiService`, `authService`, `storageService`).
3. **Environment Configuration & HTTP Client (`config/env.ts`, `services/apiClient.ts`)**: `frontend/.env.example` defines `VITE_API_BASE_URL` and `VITE_DATA_MODE` (`mock` for Day 1, `api` for Day 2). `apiClient.ts` provides a typed `fetch` wrapper with standardized `ApiClientError` handling ready for Day 2 swap without making fake network calls today.
4. **Single Source of Truth (`AppContext` + `latestDataRef`)**: `products`, `transactions`, `stockAdjustments`, and `settings` live in one shared React Context state backed by `storageService` (`smartretail_ai_data_v1`), using `latestDataRef` for synchronous sequential updates.
5. **Deterministic Seeded Mock Data (`mockData.ts`)**: Uses a seeded PRNG anchored to the current date so `7D`, `30D`, and `90D` windows always contain realistic Indian retail transactions across 6 categories and 32 products, including low-stock and out-of-stock SKUs.

### Replacing Mock Services Without Rewriting the UI
- UI components rely on canonical domain interfaces (`User`, `Product`, `InventoryAdjustment`, `Transaction`, `TransactionItem`, `DashboardMetrics`, `Forecast`, `RestockRecommendation`) defined in `frontend/src/types/index.ts` and documented in `docs/API_CONTRACT.md`.
- On Day 2, each service function in `frontend/src/services/` switches from in-memory/`localStorage` transforms to `apiClient.get/post/patch/delete` calls against FastAPI `/api/v1/*`, returning `Promise<T>` payloads matching those exact TypeScript interfaces. `AppContext` transitions to `async` actions with loading/error states while page layouts, forms, tables, and charts stay intact.

---

## 3. Important Files & Responsibilities

| Path | Responsibility |
| --- | --- |
| `frontend/.env.example` | Example environment variables (`VITE_API_BASE_URL`, `VITE_DATA_MODE`). |
| `frontend/src/config/env.ts` | Reads and normalizes Vite environment configuration. |
| `frontend/src/types/index.ts` | Canonical TypeScript models (`User`, `Product`, `InventoryAdjustment`, `Transaction`, `TransactionItem`, `DashboardMetrics`, `Forecast`, `RestockRecommendation`, `ApiErrorResponse`). |
| `frontend/src/data/mockData.ts` | Generates 32 Indian retail SKUs across 6 categories and 90 days of deterministic sales history. |
| `frontend/src/utils/formatters.ts` | Indian Rupee (`en-IN`, `₹`) and Indian date/time formatting helpers. |
| `frontend/src/utils/calculations.ts` | Stock status classification, margin calculation, date-range filtering, invoice numbering. |
| `frontend/src/services/apiClient.ts` | Typed `fetch` HTTP client prepared for Day 2 FastAPI endpoints. |
| `frontend/src/services/storageService.ts` | Read/write/reset wrapper around browser `localStorage`. |
| `frontend/src/services/productService.ts` | Product CRUD validation (unique SKU/barcode) and barcode lookup. |
| `frontend/src/services/inventoryService.ts` | Stock valuation summary and negative-stock-safe stock adjustments. |
| `frontend/src/services/transactionService.ts` | POS checkout validation, GST/discount calculation, and stock deduction. |
| `frontend/src/services/analyticsService.ts` | Dynamic `DashboardMetrics`, daily trend series, category breakdown, and top-selling products. |
| `frontend/src/services/aiService.ts` | Simulated 7D/30D `Forecast`, `RestockRecommendation[]`, and co-occurrence basket rules. |
| `frontend/src/context/AppContext.tsx` | Shared React state provider synchronizing mutations to `storageService`. |
| `frontend/src/layouts/AppLayout.tsx` | Responsive shell combining collapsible `Sidebar` and `TopBar`. |
| `frontend/src/pages/*` | The 8 application screens (`LoginPage`, `OverviewPage`, `PointOfSalePage`, `ProductsPage`, `InventoryPage`, `TransactionsPage`, `AiIntelligencePage`, `SettingsPage`). |
| `frontend/src/test/*` | Vitest unit (`services.test.ts`) and DOM integration (`app-e2e.test.tsx`) suites. |
| `docs/API_CONTRACT.md` | Proposed Day 2 FastAPI REST endpoints, schemas, validation rules, and error contracts. |
| `docs/DAY1_TEST_REPORT.md` | Detailed QA report covering automated test results, bug fixes, and browser verification status. |

---

## 4. Commands Required to Run & Verify the Application

Run from the `frontend/` directory:

```bash
cd frontend

# Optional: configure future backend env variables
cp .env.example .env.local

# Install dependencies
npm install

# Start Vite development server
npm run dev

# Run automated Vitest unit + DOM integration tests
npm test

# Run Oxlint check
npm run lint

# Type-check & build production bundle
npm run build

# Preview production build locally
npm run preview
```

---

## 5. Known Limitations (Day 1)

- **Client-Side Persistence Only**: Data is stored in browser `localStorage`; clearing site data or switching browsers resets state until Day 2 PostgreSQL/SQLite persistence is connected.
- **Demo Authentication**: `LoginPage` does not verify passwords, issue JWTs, or enforce server-side RBAC.
- **Simulated Payments & AI**: POS Cash/UPI/Card modes do not invoke payment gateways, and `AiIntelligencePage` uses heuristic calculations rather than trained ML models.
- **Single-Store Browser Scope**: Multi-counter concurrent POS stock locking requires relational database transactions on the backend.
- **Live Browser QA Pending**: Automated unit and `jsdom` DOM integration tests (`14 / 14`) passed, while live Chrome DevTools inspection (`chrome_devtools` MCP) remained blocked on the host (`DevToolsActivePort` missing). Live visual/responsive checks in Chrome should be run manually or once remote debugging is enabled.

---

## 6. Features Pending for Day 2

- Initialize FastAPI project inside `backend/` with PostgreSQL (or SQLite for local dev) and SQLAlchemy/Alembic models matching [API_CONTRACT.md](API_CONTRACT.md).
- Implement REST API endpoints for auth (JWT), products, inventory adjustments, atomic POS checkout (`SELECT ... FOR UPDATE`), analytics overview, and store settings.
- Switch `frontend/src/services/` implementations to `apiClient` (`VITE_DATA_MODE=api`) with loading/error states.
- Add backend unit & API integration tests inside `tests/`.

---

## 7. Important Concepts to Understand for Technical Interviews

1. **Separation of Concerns (UI vs. Service Layer vs. State)**: Putting business logic (stock validation, invoice calculation, data fetching) inside `services/` rather than inside React JSX makes swapping `localStorage` for FastAPI effortless and unit-testable.
2. **Single Source of Truth & Derived State**: Deriving KPIs (`totalRevenue`, `lowStockCount`, `inventoryValue`) via `useMemo` from canonical `products` and `transactions` arrays prevents dashboard drift.
3. **Atomic Checkout & Race Conditions**: On Day 1, `transactionService.processCheckout` validates stock before updating state; on Day 2, a relational database handles concurrent POS checkouts using SQL transactions (`SELECT ... FOR UPDATE` or optimistic locking) to prevent overselling.
4. **Schema Validation at Boundaries (React Hook Form + Zod vs. Pydantic)**: Validating types at runtime with Zod on the frontend and Pydantic on FastAPI prevents malformed payloads (`NaN`, negative prices, duplicate barcodes) from corrupting state.
5. **Market Basket Metrics (Support, Confidence, Lift)**:
   - **Support**: Fraction of transactions containing both Item A and Item B.
   - **Confidence**: Conditional probability `P(B|A)`.
   - **Lift**: Ratio of observed co-occurrence to independent expectation (`Lift > 1` indicates genuine affinity).
6. **Forecast Evaluation Metrics (MAPE vs. RMSE)**: `MAPE` measures percentage error across different revenue scales, while `RMSE` penalizes large rupee-magnitude forecast errors.

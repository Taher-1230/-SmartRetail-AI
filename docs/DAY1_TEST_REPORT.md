# SmartRetail AI — Day 1 QA Test Report

**Date:** 02 Dec 2026  
**Scope:** End-to-end functional, edge-case, and build verification of the Day 1 frontend (`frontend/`).

---

## 1. Executive Summary

- **Automated Unit & Service Tests (`frontend/src/test/services.test.ts`):** **10 / 10 Passed** (Vitest)
- **Automated DOM End-to-End Integration Tests (`frontend/src/test/app-e2e.test.tsx`):** **4 / 4 Multi-Step Workflows Passed** (Vitest + React Testing Library + `jsdom`, with `window.print` and `ResizeObserver` stubbed)
- **Static Checks & Production Build:**
  - `oxlint src`: **Passed** (`0 warnings`, `0 errors` across 50 files)
  - `tsc -b tsconfig.json`: **Passed** (exit code `0`)
  - `vite build`: **Passed** (`3022 modules transformed`, built `dist/` in `2.96s`)
- **Live Chrome Browser Tests (`chrome_devtools` MCP):** **NOT EXECUTED (Blocked)** — Chrome DevTools MCP could not connect because Chrome remote debugging (`DevToolsActivePort`) was unavailable on the host (`Could not find DevToolsActivePort for chrome at C:\Users\HP\AppData\Local\Google\Chrome\User Data\DevToolsActivePort`). Consequently, visual layout rendering, CSS breakpoint behavior (`1440x900`, `768x1024`, `390x844`), and native browser print-preview dialogs were **not** verified in a live Chrome process.

---

## 2. Automated Test Matrix

### A. Service Layer & Business Logic (`src/test/services.test.ts` — 10 Passed)

| # | Test Case | Status | Verification Scope |
| --- | --- | --- | --- |
| 1 | Seed dataset invariants | **Passed** | ≥ 30 products (`32`), 6 categories, >50 historical transactions, includes low-stock and out-of-stock SKUs |
| 2 | Indian currency & date formatters | **Passed** | `formatINR(124500)` → `₹1,24,500`; `formatIndianDate` → `en-IN` format |
| 3 | Product CRUD & barcode lookup | **Passed** | Create, barcode lookup, update price, delete product |
| 4 | Duplicate SKU & barcode rejection | **Passed** | Case-insensitive SKU check and exact barcode check reject duplicates |
| 5 | Product service boundary validation | **Passed** | Rejects `sellingPrice < purchasePrice`, non-digit barcode, negative stock |
| 6 | Stock adjustments & negative stock guard | **Passed** | Blocks over-deduction, zero, and fractional deltas; logs valid adjustment |
| 7 | POS checkout math, stock deduction & KPIs | **Passed** | Verifies item % discount, extra ₹ discount, 12% GST, inventory deduction, and `analyticsService.getKPIs` delta |
| 8 | POS invalid checkout guards | **Passed** | Rejects empty cart, insufficient stock, negative bill discount, excessive bill discount, and item discount > 50% |
| 9 | Rapid sequential checkout invoice uniqueness | **Passed** | Prevents duplicate invoice numbers across consecutive same-millisecond checkouts |
| 10 | `localStorage` persistence & reset | **Passed** | `saveAppData` persists modified catalog; `resetAppData` restores initial 32-SKU state |

### B. Full React DOM End-to-End Workflows (`src/test/app-e2e.test.tsx` — 4 Passed)

| # | Workflow Covered | Status | Notes |
| --- | --- | --- | --- |
| 1 | Demo login, invalid email rejection, all 7 sidebar routes, sign out | **Passed** | Verified `/login` redirect, form error on `"not-an-email"`, persona sign-in, all 7 route headings, and sign-out redirect |
| 2 | Products CRUD, search, category filter, duplicate SKU/barcode, empty state | **Passed** | Tested `"zzzzznotfound"` empty state, `"Handbags"` category filter (`6 of 32`), `sellingPrice < purchasePrice`, duplicate SKU/barcode alerts, create (`33`), edit, delete (`32`) |
| 3 | Inventory adjustments, POS billing, discounts, checkout, persistence, reset | **Passed** | Tested negative stock rejection (`99 > 14`), `+6` stock adjustment + `Adjustment History` entry, invalid/valid barcode lookup, qty `+`, excessive/negative bill discount blocking, UPI checkout, receipt modal + `window.print` mock call, empty-cart checkout disabled, stock `20 → 18`, Overview sync, unmount/remount `localStorage` persistence, and `Reset Demo Data` |
| 4 | POS stock limit, Overview date filters, Transaction empty state, AI horizons | **Passed** | Tested `7D` vs `90D` KPI recalculation, POS quantity capped at `3` units (`cannot exceed available stock`), transaction search empty state + reset, and AI `7-Day` / `30-Day` forecast toggle + demo disclaimer |

### C. Live Browser Verification (Not Executed / Blocked)

| Test Area | Status | Reason |
| --- | --- | --- |
| Live Chrome E2E & console error check at `http://localhost:5175/` | **Blocked (Not Run)** | `DevToolsActivePort` missing; Chrome remote debugging was not active on host |
| Responsive pixel/overflow audit (`1440x900`, `768x1024`, `390x844`) | **Blocked (Not Run)** | Requires live browser layout engine (`jsdom` does not compute CSS layout or `scrollWidth`) |
| Real browser print-preview rendering | **Blocked (Not Run)** | `window.print` was stubbed with `vi.fn()` in `jsdom` |

---

## 3. Defects Found & Fixed During QA

1. **Silent clamping on negative/excessive POS bill discounts (`PointOfSalePage.tsx`, `transactionService.ts`)**
   - *Issue:* Entering a negative value (e.g., `-25`) or an amount exceeding the remaining subtotal (`999999`) in `Bill Discount (₹)` was silently clamped in `totals` without showing a validation message or blocking checkout; `transactionService.processCheckout` also did not explicitly reject negative/excessive `extraDiscountAmount` or invalid `discountPercent`.
   - *Fix:* Added explicit validation in both `PointOfSalePage.tsx` (inline `role="alert"` message + disabled `Complete Checkout` button) and `transactionService.ts` (explicit error returns for negative/excessive discounts, non-integer quantities, and item discount percentages outside `0–50%`).

2. **Rapid sequential invoice/ID collision risk (`transactionService.ts`, `productService.ts`, `inventoryService.ts`)**
   - *Issue:* IDs used `Date.now()` without randomness, and `generateInvoiceNumber(existingTransactions.length)` could collide if transactions were modified or executed within the same millisecond.
   - *Fix:* Added random suffixes to generated IDs and implemented `createUniqueInvoiceNumber` to check against existing invoice numbers.

3. **Stale closure on rapid sequential state updates (`AppContext.tsx`)**
   - *Issue:* Context mutations (`addProduct`, `editProduct`, `adjustProductStock`, `completeCheckout`) read `appData` from React render closures rather than a synchronous ref, risking stale reads if invoked back-to-back in the same tick.
   - *Fix:* Introduced `latestDataRef` and synchronous `commitAppData` persisting immediately to `localStorage`.

4. **Decimal / negative text coercion in Stock Adjustment dialog (`StockAdjustmentDialog.tsx`)**
   - *Issue:* `Number.parseInt(quantity, 10)` coerced inputs like `"10.5"` or `"-5"` instead of rejecting non-whole/negative text.
   - *Fix:* Enforced `/^\d+$/` validation before parsing, rejecting negative or fractional entries with `"Enter a positive whole number of units."`.

5. **Initial Test Harness Failures (Resolved)**
   - First Vitest run hit timeouts in `jsdom` under default `5000ms` timeout and two non-unique text selectors (`INV-...` matched both modal description and receipt body; `"Last 7 Days"` matched two Overview cards; `"14 →"` matched toast + table; `"18 in stock"` matched another SKU). Resolved by configuring `testTimeout: 30000` in `frontend/vitest.config.ts` and scoping assertions in `frontend/src/test/app-e2e.test.tsx`.

---

## 4. Verification Commands & Observed Results

| Command | Environment | Result |
| --- | --- | --- |
| `npm --prefix frontend test` | Host (`BypassSandbox: true` required by Vite/Vitest config loader) | **Passed** — `2` test files, `14 / 14` tests passed (`39.30s`) |
| `npm --prefix frontend run lint` | Standard Sandbox | **Passed** — `oxlint src`: `0 warnings`, `0 errors` (`50` files) |
| `frontend\node_modules\.bin\tsc.cmd -b frontend\tsconfig.json` | Standard Sandbox | **Passed** — exit code `0` |
| `npm --prefix frontend run build` | Host (`BypassSandbox: true` required by Vite 8 / `@tailwindcss/oxide`) | **Passed** — `3022` modules transformed, built in `2.96s` |

---

## 5. Remaining Limitations & Next Steps

1. **Live Browser & Responsive Verification Pending:** Re-run visual & responsive testing in Chrome (`http://localhost:5175/`) across desktop (`1440px`), tablet (`768px`), and mobile (`390px`) once Chrome remote debugging is enabled (`chrome://inspect/#remote-debugging`), or inspect manually in a local browser.
2. **`jsdom` Chart Measurement Warning:** Recharts `ResponsiveContainer` logs zero-width/height warnings in `jsdom` stderr because `jsdom` lacks layout dimensions; actual SVG chart sizing should be visually confirmed in Chrome.
3. **Production Chunk Size Notice:** Vite reported `dist/assets/index-*.js` at `1,110.07 kB` (> 500 kB warning) due to bundling Recharts and Radix together; route-level `React.lazy` code splitting can be added later to reduce initial bundle size.
4. **Day 1 Architecture Scope:** Persistence remains browser-local (`localStorage`), authentication is demo-only, payments are simulated, and AI predictions are heuristic demo data pending Day 2 FastAPI + Day 3–4 ML integration.

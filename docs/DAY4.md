# SmartRetail — Day 4: Windows Desktop Application Development

**Target Shop:** Janta Creation (travelling bags, women's handbags, men's bags & accessories, wedding merchandise, decorative items, and festive gifts)  
**Branch:** `feature/day4-desktop`  
**Platform Target:** Windows x64 Desktop (`Electron 35` + `React 19` + `PyInstaller`-packaged `FastAPI`)

---

## 1. Strategic Objective & Scope Shift

Day 4 transitions **SmartRetail AI** from a browser-only full-stack web application into a practical, secure, installable Windows desktop POS application (**SmartRetail**) suitable for daily counter operations at **Janta Creation**.

Key priority decisions implemented in Day 4:
- **Reliability & Billing Speed First:** ML forecasting / market-basket model training is intentionally postponed until sufficient genuine non-demo shop transaction data is collected.
- **Simulated AI Replaced by Genuine Analytics:** The legacy heuristic `AiIntelligencePage` (`/ai-intelligence`) was removed and replaced with database-backed **Business Insights** (`/business-insights`), computing real metrics from PostgreSQL with `excludeDemo=true` by default.
- **Offline-Ready Frontend & Assets:** External Google Fonts CDN links (`fonts.googleapis.com` / `fonts.gstatic.com`) were removed from `frontend/index.html`, local system UI font stacks (`--font-sans` in `frontend/src/index.css`) were configured, and strict loopback Content Security Policy (`default-src 'self'`) was enforced.
- **SQLite Preparation Planned, Not Yet Migrated:** Existing Supabase PostgreSQL workflows, schemas (`0001`–`0004`), and records remain intact in Day 4; Day 5's full offline SQLite database migration is architected in [OFFLINE_MIGRATION_PLAN.md](./OFFLINE_MIGRATION_PLAN.md).

---

## 2. Implemented Capabilities

### 2.1 Electron Main / Preload / Renderer Desktop Shell (`desktop/`)
- **Main Process Lifecycle (`desktop/src/main.ts`):** Enforces single-instance lock (`app.requestSingleInstanceLock()`), initializes isolated `%LOCALAPPDATA%\SmartRetail\{dev|test|app}` storage, serves built `frontend/dist` assets via loopback HTTP (`desktop/src/static-server.ts`), spawns and supervises the local FastAPI backend (`desktop/src/backend-manager.ts`), and enforces graceful backend shutdown on window/app exit.
- **Hardened Window & Preload Bridge (`desktop/src/window-manager.ts`, `desktop/src/preload.ts`):**
  - `contextIsolation: true`, `nodeIntegration: false`, `sandbox: true`, `webSecurity: true`, `webviewTag: false`.
  - Dedicated Chromium session partition `persist:smartretail-desktop` with denied permission requests and blocked external navigation/popups.
  - Typed `window.smartretailDesktop` bridge exposing only 6 allowlisted IPC channels (`desktop:getRuntimeInfo`, `desktop:restartBackend`, `desktop:listPrinters`, `desktop:updatePrinterPreferences`, `desktop:printDocument`, `desktop:saveDocumentPdf`) and one read-only status event (`desktop:backendStatus`), all validated by sender origin + Zod schemas (`desktop/src/ipc-handlers.ts`).
- **Desktop UX (`desktop/src/menu.ts`, `frontend/src/components/desktop/DesktopGate.tsx`):**
  - Custom application menu (`File`, `Edit`, `View`, `Help`), persisted/display-clamped window bounds, startup splash screen, backend crash recovery UI (`Restart Local Service`), and an honest **Database Setup Required** screen when the packaged desktop install has no configured `DATABASE_URL` yet.

### 2.2 Per-Launch Loopback Security (`backend/app/main.py`, `backend/desktop_entry.py`, `desktop/src/main.ts`)
- **Cryptographic Per-Launch Token (`SMARTRETAIL_DESKTOP_TOKEN`):** Generated in Electron's Main Process (`randomBytes(32)`), passed strictly to the spawned backend via child process environment variables (never CLI args, renderer, preload, or logs), and injected exclusively by Main Process `desktopSession.webRequest.onBeforeSendHeaders` only when `reqOrigin === apiOrigin` AND `details.webContentsId === mainWindow.webContents.id`.
- **Anti-Impersonation Health Challenge:** `GET /health?nonce=<hex>` returns `X-SmartRetail-Desktop-Proof`, an HMAC-SHA256 digest of `smartretail-desktop-health:<nonce>` keyed by the per-launch secret, preventing another local process on loopback from impersonating SmartRetail's backend.
- **CORS Preflight & Fail-Closed Auth:** `CORSMiddleware` wraps the HTTP stack cleanly so `OPTIONS` preflight passes, while `desktop_token_middleware` fails closed (`503` if misconfigured / `403` if missing or invalid token on non-`/health` routes). `POST /_internal/shutdown` also requires the desktop launch token.
- **Redirect & Cookie Isolation:** `onHeadersReceived` cancels unexpected `3xx` redirects from the local backend so launch tokens and `HttpOnly` auth cookies cannot forward off-origin.

### 2.3 Genuine Database-Backed Business Insights (`backend/app/services/insights_service.py`, `frontend/src/pages/BusinessInsightsPage.tsx`)
- Replaced simulated AI predictions with `GET /api/insights` backed by real `products`, `categories`, `sales`, `sale_items`, `sales_returns`, and `return_items` queries:
  - **Restock Alerts (Rule-Based):** Low stock / out-of-stock / zero-buffer reorder flags vs `low_stock_threshold` plus trailing 30-day average daily velocity and days-of-cover estimates.
  - **Fast-Moving Products:** Top products ranked by net sold units (sales minus returns) in the configured lookback window (`7`/`30`/`90` days).
  - **Slow-Moving Products:** Honestly gated until `>= 5` qualifying non-demo transactions exist (`slowMovingReady`), preventing misleading flags on near-empty ledgers.
  - **Category Performance & Margin Insights:** Return-adjusted net revenue and unit velocity per category, with `grossProfit` and `grossMarginPct` strictly masked (`null`) for `employee` accounts.
  - **Demo Exclusion (`excludeDemo=true` default):** Matches Day 3 `LEGACY_DEMO` / `is_demo` separation with an explicit UI toggle.

### 2.4 Isolated Native Printing & PDF Saving (`desktop/src/printer-manager.ts`)
- Built hidden offscreen Chromium print renderer (`buildIsolatedPrintHtml`) accepting strictly Zod-validated structured invoice/receipt (`A4`, `80MM`, `58MM`) and Code 128 barcode label (`40x25`, `50x25`, `A4`) JSON payloads — **zero raw HTML passed over IPC**, and never prints dashboard chrome.
- Installed Windows printers can be discovered and assigned separately for **Default Receipt Printer** and **Default Barcode Label Printer** on `SettingsPage.tsx` (persisted in `%LOCALAPPDATA%\SmartRetail\<bucket>\config\desktop-config.json`), while `silentPrintEnabled` defaults to `false`.
- `InvoicePrintModal` and `BarcodePrintModal` route to native Windows printing and native `Save PDF` dialogs inside Electron while preserving browser `@media print` and `jsPDF` fallbacks in web mode.

### 2.5 Reproducible Packaging & PowerShell Tooling (`scripts/`)
- Isolated PyInstaller environment (`backend/.venv-pack` with `pyinstaller==6.22.3` + `pyinstaller-hooks-contrib==2026.10` on Python `3.14.3`) so packaging dependencies do not pollute `backend/.venv`.
- `scripts/build-backend.ps1`, `scripts/dev-desktop.ps1`, `scripts/build-desktop.ps1`, `scripts/generate-icon.py`, and `desktop/electron-builder.yml` produce `desktop/dist-installer/SmartRetail-Setup-0.1.0.exe` and `SmartRetail-Setup-0.1.0.exe.sha256` without bundling `.env`, DBs, logs, or test suites.

---

## 3. Non-Goals & Deferred Work for Day 5

- **Day 5 Offline SQLite Engine:** Database persistence still requires a configured `DATABASE_URL` (PostgreSQL in Day 4); full SQLite runtime switching, batch migrations, and WAL backup/restore ship in Day 5 ([OFFLINE_MIGRATION_PLAN.md](./OFFLINE_MIGRATION_PLAN.md)).
- **Code Signing Certificate:** The preview NSIS installer is unsigned (Windows SmartScreen warnings are expected on first manual run until an Authenticode certificate is applied).
- **Physical Counter Verification:** Live NSIS end-to-end manual installation, 58mm/80mm/40×25mm hardware printer alignment, and physical USB barcode scanner tests are pending manual user verification on Windows.

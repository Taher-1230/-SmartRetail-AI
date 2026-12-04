# SmartRetail AI — AI-Powered Retail Management & Business Intelligence Platform

A full-stack retail operations and business intelligence platform built for Indian retail stores, configured in Day 3 for **Janta Creation** (travelling bags, women's handbags, men's bags & accessories, wedding merchandise, decorative items, and festive gifts).

## Monorepo Structure

```text
SmartRetail-AI/
├── desktop/      # Electron 35 desktop shell, loopback static server, IPC & Windows NSIS packaging (Day 4)
├── frontend/     # React 19 + TypeScript + Vite + Tailwind CSS + jsbarcode + jsPDF
├── backend/      # FastAPI + SQLAlchemy 2.x + Alembic + PostgreSQL + PyInstaller desktop entry
├── scripts/      # PowerShell desktop dev/build/packaging scripts & Windows icon generator
├── ml/           # Demand forecasting & market basket models (Postponed until shop data collection)
├── tests/        # Cross-stack integration & E2E suites (Day 5 offline verification)
├── docs/         # Architecture, Day 1–4 reports, build guide, SQLite migration plan & retail SOPs
├── README.md
└── .gitignore
```

## Implemented Features (Through Day 3)

### Core Platform & Security (Days 1–2)
- **Authentication & RBAC (`backend/app/routers/auth.py`, `users.py`)**: Argon2 password hashing (`argon2-cffi`), signed HS256 JWT in `HttpOnly` `SameSite=Lax` cookies, CSRF `Origin`/`Referer` verification on cookie mutations, and backend cost/profit masking for `employee` accounts.
- **Database Security (`backend/alembic/`)**: Alembic migrations `0001`–`0004` against Supabase PostgreSQL over SSL, numeric `Decimal` precision, check/unique/FK constraints, and Row Level Security enabled with `anon`/`authenticated` Data API privileges revoked on all 14 tables.
- **Atomic POS & Concurrency Protection**: Deadlock-ordered `SELECT ... FOR UPDATE` row locks with `.execution_options(populate_existing=True)`, `Idempotency-Key` checkout/return deduplication, soft deactivation (`is_active = false`), and preserved Day 2 demo records tagged `LEGACY_DEMO`.

### Day 3 Advanced Retail Operations
- **Database-Backed Store Customization (`store_settings`)**: Singleton PostgreSQL settings row initialized for **Janta Creation** (`is_gst_registered = false`, blank unverified contact/GSTIN/return-policy fields, `admin`-only updates).
- **Internal Code 128 Barcodes & Label Sheets**: Atomic sequence generation (`JC-100001+` via `document_counters`), `jsbarcode` SVG previews, and printable **40×25 mm**, **50×25 mm**, and **A4** adhesive label sheets (`BarcodePrintModal`).
- **USB Scanner POS & Shortcuts**: Global keyboard-wedge scan capture, repeated-scan quantity increment, `F2`/`F4`/`F8`/`F9`/`Escape` shortcuts, cash tendered/change tracking, and Web Audio tones.
- **Configurable Tax & Immutable Receipts**: Per-product HSN codes and tax slabs (`0%–28%`), `EXCLUSIVE`/`INCLUSIVE` pricing, `CGST/SGST/IGST` breakdowns when GST-registered vs GST-free **Ordinary Retail Bills** when unregistered, proportional remainder-safe discount allocation, A4/80mm/58mm print layouts, and offline `jsPDF` invoice download.
- **Suppliers, Purchases & Weighted Average Cost (`suppliers`, `purchases`)**: Supplier directory with GSTIN validation, purchase drafts, and atomic receipt confirmation updating stock and Weighted Average Cost (`409 BELOW_COST_SELLING` protection).
- **Sales Returns & Netted Analytics (`sales_returns`)**: Admin-only partial/full return processing separating `RESELLABLE` restocks from zero-stock-change `DAMAGED` audit logs, with automatic dashboard return netting.
- **CSV / XLSX Import & Export**: Safe two-step CSV/XLSX bulk product import (`preview` + `confirm`) with zip-bomb guards and spreadsheet formula-injection sanitization on exports.

### Day 4 Windows Desktop Application
- **Electron 35 Desktop Shell (`desktop/`)**: Dedicated sandboxed renderer (`contextIsolation: true`, `nodeIntegration: false`, `sandbox: true`), loopback static UI server with offline CSP (`default-src 'self'`), zero Google Fonts CDNs, persistent clamped window bounds, and separated `%LOCALAPPDATA%\SmartRetail\{dev|test|app}` directories.
- **Loopback Mutual Security**: Per-launch CSPRNG `SMARTRETAIL_DESKTOP_TOKEN` confined strictly to Electron Main + FastAPI env, injected on main-window backend requests only, paired with `/health?nonce=<hex>` HMAC-SHA256 `X-SmartRetail-Desktop-Proof` verification and protected `POST /_internal/shutdown`.
- **Reproducible Packaging (`scripts/build-desktop.ps1`)**: Isolated `backend/.venv-pack` (`pyinstaller==6.22.3` on Python `3.14.3`) builds `backend/dist/smartretail-backend/smartretail-backend.exe` and `electron-builder` outputs `desktop/dist-installer/SmartRetail-Setup-0.1.0.exe` (with `.sha256`) without bundling `.env` or private databases.
- **Database-Backed Business Insights (`GET /api/insights`, `BusinessInsightsPage`)**: Replaces simulated AI heuristics with real SQL restock alerts, fast/slow-moving products (`slowMovingReady` gated on `>=5` txns), category margin breakdowns (`employee` profit masking), and `excludeDemo=true` filtering.
- **Isolated Windows Printing & PDF Export**: Typed IPC (`desktop/src/printer-manager.ts`) renders hidden offscreen A4/80mm/58mm invoices and Code 128 barcode labels (`40×25 mm`, `50×25 mm`, `A4`), configurable default receipt/barcode printers on `SettingsPage`, and native Save PDF dialogs.

## Quick Start

### 1. Desktop Mode (Recommended)
Run Windows desktop development mode (`Vite` + `Electron` + local `FastAPI`):
```powershell
npm --prefix desktop install
powershell -ExecutionPolicy Bypass -File scripts\dev-desktop.ps1
```

Build the Windows NSIS x64 preview installer (`SmartRetail-Setup-0.1.0.exe`):
```powershell
powershell -ExecutionPolicy Bypass -File scripts\build-desktop.ps1
```
See [docs/DESKTOP_BUILD_GUIDE.md](docs/DESKTOP_BUILD_GUIDE.md) for isolated `.venv-pack` setup and runtime configuration (`%LOCALAPPDATA%\SmartRetail\app\config\runtime.env`).

### 2. Backend Web Dev (`backend/`)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
# Set your Supabase Session Pooler DATABASE_URL and JWT_SECRET_KEY in backend/.env
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe scripts/create_admin.py
.\.venv\Scripts\python.exe scripts/seed_demo_data.py
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

Reset an admin password securely:
```powershell
.\backend\.venv\Scripts\python.exe backend\scripts\reset_admin_password.py
```

### 3. Frontend Web Dev (`frontend/`)
```powershell
cd frontend
Copy-Item .env.example .env.local
npm install
npm run dev
```

### Verification Commands
```powershell
.\backend\.venv\Scripts\python.exe -m pytest backend\tests -c backend\pytest.ini -v
npm --prefix frontend run lint
.\frontend\node_modules\.bin\tsc.cmd -b frontend\tsconfig.json
npm --prefix frontend test
npm --prefix frontend run build
npm --prefix desktop run lint
npm --prefix desktop test
```

## Current Limitations

- **Offline Billing & SQLite Storage Deferred to Day 5**: Packaged desktop builds intentionally bundle zero credentials or `.env` files (no development Supabase credentials configured) and display a **Database Setup Required** screen until `DATABASE_URL` is provided; embedded local SQLite persistence (`BEGIN IMMEDIATE`, WAL recovery, integer-paise precision) is scheduled for Day 5 ([docs/OFFLINE_MIGRATION_PLAN.md](docs/OFFLINE_MIGRATION_PLAN.md)).
- **Unsigned Preview Installer & Remaining Manual Desktop Verification Pending**: Manual NSIS installation (`SmartRetail-Setup-0.1.0.exe`), offline startup, single-instance lock, graceful backend shutdown, native Windows chrome/menu/branding, and the **Database Setup Required** React screen are verified; authenticated end-to-end desktop billing/POS/print flows remain **Pending** Day 5 database integration and manual confirmation (Windows SmartScreen warning is expected until Authenticode code signing is added).
- **Physical Printer & USB Scanner Hardware Testing Pending**: Native Windows printing and Code 128 label sheets (`80mm`/`58mm`/`40×25mm`/`50×25mm`/`A4`) and physical USB HID scanner calibration remain **Pending** physical shop hardware verification.
- **ML Training Postponed**: Legacy simulated AI heuristics were replaced by database-backed **Business Insights** (`BusinessInsightsPage`); ML forecasting remains intentionally deferred until sufficient genuine counter transaction history is collected.
- **Statutory GST Compliance**: Configurable HSN, inclusive/exclusive, and CGST/SGST/IGST invoice utilities are provided for shop billing convenience without claiming statutory GST/GSTR legal certification.
- **Separate Dev & Production Databases Required**: Development currently points at the configured Supabase project; provision a dedicated production database separate from development/staging before live Janta Creation counter deployment.
- **Partial JSON Backup Limitation**: The pre-migration Day 2 JSON snapshot covers category, product, and sale header records for isolated recovery testing (`1`/`6`/`32`/`128` rows), but excludes `sale_items` (`297`), `stock_movements` (`29`), and user credentials; enable automated Supabase backups / `pg_dump` for production disaster recovery.
- **Demo/Test Isolation Boundaries**: `sales` (`isDemo`, `LEGACY_DEMO`) support `excludeDemo=true` exclusion across dashboards, Business Insights, transaction history, returns, and sales exports for reporting and future ML training, whereas **test purchases and inventory adjustments are not isolated from live inventory** (`suppliers`, `purchases`, and `POST /api/inventory/adjust` mutate live shelf stock and Weighted Average Cost directly).
- **Gross Profit vs. Net Operating Profit**: Analytics compute return-adjusted gross profit (`net pre-tax revenue - historical COGS`) rather than accounting for rent, staff payroll, or utilities.

## Documentation
- [docs/DAY4.md](docs/DAY4.md) — Day 4 Windows desktop architecture summary, Business Insights, and deferred Day 5 scope.
- [docs/DESKTOP_ARCHITECTURE.md](docs/DESKTOP_ARCHITECTURE.md) — Three-process Electron security model, loopback mutual auth, AppData separation, and isolated printing.
- [docs/DESKTOP_BUILD_GUIDE.md](docs/DESKTOP_BUILD_GUIDE.md) — Reproducible PyInstaller (`backend/.venv-pack`) + NSIS build guide.
- [docs/OFFLINE_MIGRATION_PLAN.md](docs/OFFLINE_MIGRATION_PLAN.md) — Day 5 offline SQLite blueprint (locking, WAC, paise precision, WAL backups).
- [docs/DAY4_TEST_REPORT.md](docs/DAY4_TEST_REPORT.md) — Observed Day 4 automated tests, compiled `.exe` smoke results, and pending manual desktop verification.
- [docs/DAY3.md](docs/DAY3.md) & [docs/DAY3_TEST_REPORT.md](docs/DAY3_TEST_REPORT.md) — Day 3 Janta Creation retail operations implementation and verification results.
- [docs/DATABASE_SCHEMA.md](docs/DATABASE_SCHEMA.md) — Full PostgreSQL schema (`0001`–`0004`), constraints, and RLS lockdown.
- [docs/API_CONTRACT.md](docs/API_CONTRACT.md) — FastAPI REST endpoints through Day 3.
- [docs/BARCODE_GUIDE.md](docs/BARCODE_GUIDE.md) — Internal Code 128 generation, label printing (`40×25 mm`, `50×25 mm`, `A4`), and USB scanner POS shortcuts.
- [docs/RETAIL_WORKFLOW.md](docs/RETAIL_WORKFLOW.md) — Daily Janta Creation store operations SOP and GST billing disclaimer.
- [docs/DAY2.md](docs/DAY2.md) & [docs/DAY2_TEST_REPORT.md](docs/DAY2_TEST_REPORT.md) — Day 2 integration documentation.

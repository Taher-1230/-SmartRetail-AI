# SmartRetail AI — Offline-First Retail Management Platform (Janta Creation)

A full-stack offline-first Windows desktop and web retail management platform built for Indian retail stores, configured for **Janta Creation** (travelling bags, women's handbags, men's bags & accessories, wedding merchandise, decorative items, and festive gifts).

## Day 7 Windows release candidate

SmartRetail `1.0.0-rc.2` includes the Day 6 business workflows, Day 7 RC.1 corrections to reservations, exact-value display, business dates, financial reports, print formats and desktop shutdown, and RC.2 stabilization fixes (trusted recovery clipboard IPC, empty-category navigation guidance, SQLite/Demo environment wording, Decimal-string invoice PDF normalization, styled multi-sheet sales/returns XLSX exports, Overview chart tooltip & POS override clarity). It uses the existing Windows application ID and workspace paths. See the [verification report](docs/DAY7_TEST_REPORT.md) for the installer and checksum, [manual acceptance](docs/DAY7_MANUAL_ACCEPTANCE.md) for an isolated workspace and expected totals, and the [deployment guide](docs/PRODUCTION_DEPLOYMENT_GUIDE.md) for the workstation sign-off.

## Monorepo Structure

```text
SmartRetail-AI/
├── desktop/      # Electron 45 desktop shell, DPAPI secret store, IPC, printer & NSIS packaging (Days 4–5)
├── frontend/     # React 19 + TypeScript + Vite + Tailwind CSS + Setup/Recovery Wizard + jsbarcode + jsPDF
├── backend/      # FastAPI + SQLAlchemy 2.x + Alembic + Offline SQLite (WAL/BEGIN IMMEDIATE) + PostgreSQL web support
├── scripts/      # PowerShell desktop dev/build/packaging scripts & Windows icon generator
├── ml/           # Demand forecasting & market basket models (Postponed until genuine shop data collection)
├── docs/         # Architecture, Days 1–7 reports, SQLite/financial/backup/setup guides & retail SOPs
├── README.md
└── .gitignore
```

## Implemented Features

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
- **Electron 45 Desktop Shell (`desktop/`)**: Dedicated sandboxed renderer (`contextIsolation: true`, `nodeIntegration: false`, `sandbox: true`), loopback static UI server with offline CSP (`default-src 'self'`), zero Google Fonts CDNs, persistent clamped window bounds, and separated `%LOCALAPPDATA%\SmartRetail\{dev|test|app}` directories.
- **Loopback Mutual Security**: Per-launch CSPRNG `SMARTRETAIL_DESKTOP_TOKEN` confined strictly to Electron Main + FastAPI env, injected on main-window backend requests only, paired with `/health?nonce=<hex>` HMAC-SHA256 `X-SmartRetail-Desktop-Proof` verification and protected `POST /_internal/shutdown`.
- **Reproducible Packaging (`scripts/build-desktop.ps1`)**: Isolated `backend/.venv-pack` (`pyinstaller==6.22.3` on Python `3.14.3`) builds `backend/dist/smartretail-backend/smartretail-backend.exe` and `electron-builder` writes a versioned installer and checksum under `desktop/dist-installer/` without bundling `.env` or private databases.
- **Database-Backed Business Insights (`GET /api/insights`, `BusinessInsightsPage`)**: Replaces simulated AI heuristics with real SQL restock alerts, fast/slow-moving products (`slowMovingReady` gated on `>=5` txns), category margin breakdowns (`employee` profit masking), and `excludeDemo=true` filtering.
- **Isolated Windows Printing & PDF Export**: Typed IPC (`desktop/src/printer-manager.ts`) renders hidden offscreen A4/80mm/58mm invoices and Code 128 barcode labels (`40×25 mm`, `50×25 mm`, `A4`), configurable default receipt/barcode printers on `SettingsPage`, and native Save PDF dialogs.

### Day 5 Offline Retail (`0.2.2`)
- **Offline SQLite Persistence & Concurrency (`backend/app/database.py`, Migration `0005`)**: Packaged desktop installs run completely offline using `%LOCALAPPDATA%\SmartRetail\app\data\smartretail.db` (`WAL` mode, `PRAGMA foreign_keys = ON`, `BEGIN IMMEDIATE` write transactions with bounded lock retries), while preserving PostgreSQL web mode. Desktop Demo Mode always uses its separate SQLite file.
- **Exact Minor-Unit Financial Precision (`backend/app/utils/money.py`)**: `ExactMoney` (`INTEGER × 100` paise), `ExactWacCost` (`INTEGER × 10,000` 4-dec sub-paise), and `ExactRate` (`INTEGER × 100` basis points) on SQLite match PostgreSQL `NUMERIC` totals to the exact paise and reject binary `float` arithmetic.
- **5-Step First-Time Setup Wizard & Recovery Guard**: Fresh desktop setups initialize store settings (zero fake defaults, GST off by default), admin account, and single-use `SR-XXXX-...` recovery code cleanly; missing or corrupted initialized production DBs refuse silent overwrite and boot to **Database Recovery Required**.
- **Windows DPAPI & Offline Account Recovery**: Separate per-environment JWT secrets stored via Electron `safeStorage` (fail-closed if unavailable), single-use rate-limited recovery code reset, and `token_version` session revocation.
- **Isolated Demo Mode (`smartretail_demo.db`)**: Completely separate AppData folder/database/keys with a persistent amber **Demo Mode** banner (`demo-admin@smartretail.example` / `DemoAdmin!2026`).
- **Backups and Restore** use the SQLite Online Backup API, checksum sidecars, a catch-up check on launch, and optional external copies. Restore requires a current administrator or backup administrator during recovery, checks ledger identity, and uses durable recovery metadata. See the [Day 5 test report](docs/DAY5_TEST_REPORT.md).

### Day 6 Business Management (`0.3.0`)

- **Customers and Udhaar** add credit policies, split tenders, collections, statements, return credits and recorded refunds.
- **Supplier payables, expenses and cash register** add balances, payment vouchers and closing variances. Financial reports separate goods costs, expenses, tax, outstanding balances and tender flows.
- **Wholesale pricing and wedding orders** add quantity tiers, approved price overrides, quotations, reservations, advances and final invoicing.
- **Upgrade and recovery** support verified v0.2.2 SQLite backups and preserve the Real Store and Demo workspaces.

[Day 6 implementation](docs/DAY6.md) · [Test report](docs/DAY6_TEST_REPORT.md) · [Business operations guide](docs/BUSINESS_OPERATIONS_GUIDE.md)

## Quick Start

### 1. Desktop Mode (Recommended)
Use the Windows setup commands and isolated desktop data root in [AGENTS.md](AGENTS.md) to run Vite, Electron, and local FastAPI.

Build the Windows NSIS x64 installer (`SmartRetail-Setup-0.3.0.exe`):
```powershell
powershell -ExecutionPolicy Bypass -File scripts\build-desktop.ps1
```
See [docs/DESKTOP_BUILD_GUIDE.md](docs/DESKTOP_BUILD_GUIDE.md), [docs/FIRST_TIME_SETUP_GUIDE.md](docs/FIRST_TIME_SETUP_GUIDE.md), and [docs/BACKUP_RESTORE_GUIDE.md](docs/BACKUP_RESTORE_GUIDE.md).

### 2. Backend Web Dev (`backend/`)

Provision a disposable development PostgreSQL database before running these commands.

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
# Set the disposable development DATABASE_URL and a local JWT_SECRET_KEY in backend/.env
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m scripts.create_admin
.\.venv\Scripts\python.exe -m scripts.seed_demo_data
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

- Comprehensive operator acceptance, installed-workstation upgrade, USB scanner and physical printer testing are scheduled for Day 7. See the [Day 6 test report](docs/DAY6_TEST_REPORT.md) for packaged verification.
- **Physical Printer & USB Scanner Hardware Testing Pending**: Native Windows printing and Code 128 label sheets (`80mm`/`58mm`/`40×25mm`/`50×25mm`/`A4`) and physical USB HID scanner calibration remain **Pending** physical shop hardware verification.
- **ML Training Postponed**: Legacy simulated AI heuristics were replaced by database-backed **Business Insights** (`BusinessInsightsPage`); ML forecasting remains intentionally deferred until sufficient genuine counter transaction history is collected.
- **Statutory GST Compliance**: Configurable HSN, inclusive/exclusive, and CGST/SGST/IGST invoice utilities are provided for shop billing convenience without claiming statutory GST/GSTR legal certification.
- **Separate Web Production Database & PostgreSQL Migration Policy**: Packaged desktop builds are fully offline SQLite; existing web/Supabase deployments require provisioning a dedicated production database and running `alembic upgrade head` intentionally during maintenance.
- **Test Purchases vs. Real Shop Data**: In the web database, `sales` support `excludeDemo=true` exclusion whereas test purchases and inventory adjustments mutate live inventory directly; on desktop, use **Isolated Demo Mode** (`smartretail_demo.db`) for practice so real shop stock and WAC remain untouched.
- **Gross Profit vs. Net Operating Profit**: Analytics compute return-adjusted gross profit (`net pre-tax revenue - historical COGS`) rather than accounting for rent, staff payroll, or utilities.

## Documentation
- [AGENTS.md](AGENTS.md) — Architecture, development, testing, packaging, and contribution rules.
- [docs/DAY5.md](docs/DAY5.md) & [docs/DAY5_TEST_REPORT.md](docs/DAY5_TEST_REPORT.md) — Day 5 offline retail architecture summary and verification results.
- [docs/SQLITE_ARCHITECTURE.md](docs/SQLITE_ARCHITECTURE.md) — SQLite WAL mode, `BEGIN IMMEDIATE` concurrency, migration `0005`, and DB integrity guards.
- [docs/FINANCIAL_PRECISION.md](docs/FINANCIAL_PRECISION.md) — Integer minor-unit precision, 4-decimal WAC costing policy, and PostgreSQL/SQLite parity.
- [docs/FIRST_TIME_SETUP_GUIDE.md](docs/FIRST_TIME_SETUP_GUIDE.md) — 5-step Setup Wizard, single-use recovery code reset, and Demo Mode switching.
- [docs/BACKUP_RESTORE_GUIDE.md](docs/BACKUP_RESTORE_GUIDE.md) — Online Backup API snapshots, SHA-256 verification, and staged atomic restore.
- [docs/DAY4.md](docs/DAY4.md) & [docs/DAY4_TEST_REPORT.md](docs/DAY4_TEST_REPORT.md) — Day 4 Electron desktop shell architecture and preview verification.
- [docs/DESKTOP_ARCHITECTURE.md](docs/DESKTOP_ARCHITECTURE.md) — Three-process Electron security model, loopback mutual auth, AppData separation, and isolated printing.
- [docs/DESKTOP_BUILD_GUIDE.md](docs/DESKTOP_BUILD_GUIDE.md) — Reproducible PyInstaller (`backend/.venv-pack`) and NSIS build guide.
- [docs/DAY3.md](docs/DAY3.md) & [docs/DAY3_TEST_REPORT.md](docs/DAY3_TEST_REPORT.md) — Day 3 Janta Creation retail operations implementation and verification results.
- [docs/DATABASE_SCHEMA.md](docs/DATABASE_SCHEMA.md) — Full relational schema (`0001`–`0005`), constraints, and dual-dialect support.
- [docs/API_CONTRACT.md](docs/API_CONTRACT.md) — FastAPI REST endpoints through Day 5.
- [docs/BARCODE_GUIDE.md](docs/BARCODE_GUIDE.md) — Internal Code 128 generation, label printing (`40×25 mm`, `50×25 mm`, `A4`), and USB scanner POS shortcuts.
- [docs/RETAIL_WORKFLOW.md](docs/RETAIL_WORKFLOW.md) — Daily Janta Creation store operations SOP and GST billing disclaimer.
- [docs/DAY2.md](docs/DAY2.md) & [docs/DAY2_TEST_REPORT.md](docs/DAY2_TEST_REPORT.md) — Day 2 integration documentation.

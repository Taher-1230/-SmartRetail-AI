# SmartRetail AI — AI-Powered Retail Management & Business Intelligence Platform

A full-stack retail operations and business intelligence platform built for Indian retail stores, configured in Day 3 for **Janta Creation** (travelling bags, women's handbags, men's bags & accessories, wedding merchandise, decorative items, and festive gifts).

## Monorepo Structure

```text
SmartRetail-AI/
├── frontend/     # React 19 + TypeScript + Vite + Tailwind CSS + jsbarcode + jsPDF
├── backend/      # FastAPI + SQLAlchemy 2.x + Alembic + PostgreSQL + openpyxl
├── ml/           # Demand forecasting & market basket models (Planned Day 4)
├── tests/        # Cross-stack integration & E2E suites (Planned Day 5)
├── docs/         # Architecture docs, DB schema, API contract, barcode & retail SOPs, test reports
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

## Quick Start

### 1. Backend (`backend/`)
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

### 2. Frontend (`frontend/`)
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
```

## Current Limitations

- **Simulated AI Intelligence (Scheduled Day 4)**: `AiIntelligencePage` uses heuristic calculations on historical catalog/sales data rather than trained ML forecasting/market-basket models.
- **Thermal/USB Hardware Calibration**: Direct raw ESC/POS USB printer drivers are not included; receipt and barcode label printing rely on browser `@media print` layouts (`80mm`/`58mm`/`40×25mm`/`A4`) and `jsPDF` downloads (`Rs.` ASCII formatting), and physical USB scanner / printer hardware compatibility was not verified on hardware in this environment.
- **Statutory GST Compliance**: Configurable HSN, inclusive/exclusive, and CGST/SGST/IGST invoice utilities are provided for shop billing convenience without claiming statutory GST/GSTR legal certification.
- **Separate Dev & Production Databases Required**: Development currently points at the configured Supabase project; provision a dedicated production Supabase database separate from development/staging before live Janta Creation counter deployment.
- **Partial JSON Backup Limitation**: The pre-migration Day 2 JSON snapshot covers category, product, and sale header records for isolated recovery testing (`1`/`6`/`32`/`128` rows), but excludes `sale_items` (`297`), `stock_movements` (`29`), and user credentials; enable automated Supabase backups / `pg_dump` for production disaster recovery.
- **Demo/Test Isolation Boundaries**: `sales` (`isDemo`, `LEGACY_DEMO`) support `excludeDemo=true` exclusion across dashboards, transaction history, returns, and sales exports for reporting and ML training, whereas **test purchases and inventory adjustments are not isolated from live inventory** (`suppliers`, `purchases`, and `POST /api/inventory/adjust` mutate live shelf stock and Weighted Average Cost directly).
- **Manual Browser Verification Deferred to Day 5**: Automated Chrome DevTools click-through could not attach (`DevToolsActivePort` unavailable), and live manual browser walkthroughs are explicitly deferred as **Pending** for Day 5 final acceptance testing (frontend behavior is currently verified via Vitest mocked-HTTP tests alongside live PostgreSQL isolated-schema integration tests).
- **Gross Profit vs. Net Operating Profit**: Analytics compute return-adjusted gross profit (`net pre-tax revenue - historical COGS`) rather than accounting for rent, staff payroll, or utilities.

## Documentation
- [docs/DAY3.md](docs/DAY3.md) — Day 3 implementation overview, Janta Creation customization, security, and deferred scope.
- [docs/DAY3_TEST_REPORT.md](docs/DAY3_TEST_REPORT.md) — Actual PostgreSQL, Pytest, Vitest, HTTP, and security verification results.
- [docs/DATABASE_SCHEMA.md](docs/DATABASE_SCHEMA.md) — Full PostgreSQL schema (`0001`–`0004`), constraints, and RLS lockdown.
- [docs/API_CONTRACT.md](docs/API_CONTRACT.md) — FastAPI REST endpoints through Day 3.
- [docs/BARCODE_GUIDE.md](docs/BARCODE_GUIDE.md) — Internal Code 128 generation, label printing (`40×25 mm`, `50×25 mm`, `A4`), and USB scanner POS shortcuts.
- [docs/RETAIL_WORKFLOW.md](docs/RETAIL_WORKFLOW.md) — Daily Janta Creation store operations SOP and GST billing disclaimer.
- [docs/DAY2.md](docs/DAY2.md) & [docs/DAY2_TEST_REPORT.md](docs/DAY2_TEST_REPORT.md) — Day 2 integration documentation.

# SmartRetail AI — AI-Powered Retail Management & Business Intelligence Platform

A full-stack retail operations and business intelligence platform built for small and medium-sized Indian retailers specializing in **travelling bags, handbags, men's accessories, wedding merchandise, decorative products, and festive combos**.

## Monorepo Structure

```text
SmartRetail-AI/
├── frontend/     # React + TypeScript + Vite + Tailwind CSS + shadcn/ui
├── backend/      # FastAPI + SQLAlchemy 2.x + Alembic + Supabase PostgreSQL
├── ml/           # Demand forecasting & market basket models (Planned Days 3–4)
├── tests/        # Cross-stack integration & E2E test suites (Planned Day 5)
├── docs/         # Engineering guides, DB schema, API contract, and QA reports
├── README.md
└── .gitignore
```

## Implemented Features (Through Day 2)

- **Authentication & RBAC (`backend/app/routers/auth.py`, `users.py`)**: Argon2 password hashing (`argon2-cffi`), signed HS256 JWTs stored in `HttpOnly`, `SameSite=Lax` cookies, repeated login/logout handling, global `401` session expiration redirect, and `admin` vs `employee` role-based permissions.
- **Database Security & Migrations (`backend/alembic/`)**: Alembic migrations (`0001_initial_schema`, `0002_enable_rls_lockdown`), PostgreSQL check/unique/FK constraints, `NUMERIC(12, 2)` monetary precision, and Row Level Security enabled with `anon`/`authenticated` Data API table privileges revoked.
- **Catalog & Barcode Lookup (`backend/app/routers/products.py`, `categories.py`)**: CRUD for Indian retail categories and SKUs with duplicate SKU/barcode protection (`409`), selling price validation (`>= purchasePrice`), barcode endpoint (`GET /api/products/barcode/{barcode}`), and soft deactivation (`is_active = false`) for products referenced by sales.
- **Inventory Tracking (`backend/app/routers/inventory.py`)**: Live stock valuation, low-stock / out-of-stock alerts, row-locked adjustments (`SELECT ... FOR UPDATE OF products`), negative-stock prevention (`409 NEGATIVE_STOCK`), and immutable `stock_movements` audit logs.
- **Atomic POS Billing (`backend/app/routers/sales.py`)**: Server-authoritative totals and GST calculation, row-locked multi-item checkout (`POST /api/sales`) with deadlock-safe UUID ordering, automatic rollback on partial stock failure, `Idempotency-Key` deduplication, historical price/cost snapshots in `sale_items`, transaction history filtering, and printable GST receipts.
- **Dashboard Analytics (`backend/app/routers/dashboard.py`)**: Database-computed KPIs (revenue, gross profit, transaction count, low-stock count), revenue trend series, category breakdown, and top-performing SKUs.
- **Admin & Demo Tooling (`backend/scripts/`)**: CLI scripts for secure initial admin creation (`create_admin.py`), password reset (`reset_admin_password.py`), and idempotent 90-day demonstration dataset seeding (`seed_demo_data.py`).
- **React Frontend (`frontend/`)**: Responsive enterprise UI integrated with FastAPI via `VITE_API_BASE_URL` and cookie credentials, explicit error/retry states without silent mock fallbacks, and role-scoped controls.

## Quick Start

### 1. Backend (`backend/`)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
# Edit backend/.env with your Supabase Session Pooler DATABASE_URL and JWT_SECRET_KEY
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe scripts/create_admin.py
.\.venv\Scripts\python.exe scripts/seed_demo_data.py
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

To reset an administrator password later without exposing credentials:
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
backend\.venv\Scripts\python.exe -m pytest backend\tests -c backend\pytest.ini -v
npm --prefix frontend test
npm --prefix frontend run lint
npm --prefix frontend run build
```

## Current Limitations (End of Day 2)

- **Stateless JWT Cookies (No Server-Side Revocation)**: `smartretail_access_token` is a stateless HS256 JWT (default 60-minute TTL) without a database token-blocklist or `token_version` column; existing tokens remain valid until expiration or explicit client logout/cookie deletion.
- **CSRF Protection Relies on `SameSite=Lax` & CORS**: State-changing endpoints expect `application/json` and are protected by `SameSite=Lax` cookies plus explicit `CORS` origin whitelisting (`CORS_ORIGINS`), without a separate double-submit CSRF header token.
- **Simulated AI Intelligence**: `AiIntelligencePage` computes demand forecasts, restocking suggestions, and basket pairings heuristically from live catalog/sales records until ML pipelines are implemented in Days 3–4.
- **Store Settings & Payment Recording**: Receipt header/business display preferences (`SettingsPage`) remain stored in browser `localStorage` as non-sensitive UI settings, and POS payment methods (`Cash`, `UPI`, `Card`) record payment mode metadata without external payment gateway settlement.
- **Gross Profit vs. Net Profit**: Analytics report gross profit (`net pre-tax revenue - historical COGS`) rather than net profit (operating expenses like rent/payroll are not modeled yet).

## Documentation
- [docs/DAY2.md](docs/DAY2.md) — Day 2 architecture decisions, auth/checkout flow, setup, and limitations.
- [docs/DATABASE_SCHEMA.md](docs/DATABASE_SCHEMA.md) — ER diagram, table definitions, decimal precision, and database constraints.
- [docs/API_CONTRACT.md](docs/API_CONTRACT.md) — FastAPI REST endpoints, schemas, validation rules, and error payloads.
- [docs/DAY2_TEST_REPORT.md](docs/DAY2_TEST_REPORT.md) — Honest Day 2 automated, PostgreSQL, security, and verification report.
- [docs/DAY1.md](docs/DAY1.md) & [docs/DAY1_TEST_REPORT.md](docs/DAY1_TEST_REPORT.md) — Day 1 baseline documentation.

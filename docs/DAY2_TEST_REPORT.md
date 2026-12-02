# SmartRetail AI — Day 2 QA, PostgreSQL & Security Verification Report

**Date:** 02 Dec 2026  
**Scope:** FastAPI backend, Supabase PostgreSQL migrations (`0001_initial_schema`, `0002_enable_rls_lockdown`), PostgreSQL concurrency/rollback/idempotency verification, security review (RLS, public API exposure, auth, CSRF, RBAC), React frontend HTTP integration, and production build checks.

---

## 1. Executive Summary

| Verification Suite | Scope / Environment | Result | Details |
| --- | --- | --- | --- |
| Backend Automated Suite (`pytest`) | Isolated SQLite memory DB | **7 / 7 Passed** (`4.40s`) | Includes repeated login/logout cycles & `reset_admin_password.py` CLI test |
| Isolated PostgreSQL Concurrency & Rollback (`pg_concurrency_test.py`) | Real Supabase PostgreSQL (ephemeral temp schema) | **4 / 4 Passed** | Verified multi-item rollback, `FOR UPDATE` race conflict, idempotency replay, and stock adjustment lock |
| Isolated PostgreSQL HTTP API Suite (`pg_http_e2e.py`) | Real Supabase PostgreSQL (ephemeral temp schema) | **7 / 7 Passed** | Verified all FastAPI routers, repeated login/logout cycles, RBAC, barcode lookup, snapshots, dashboard metrics, and fresh-client persistence |
| Live Supabase Schema, RLS & Seed Consistency | Real Supabase `public` schema | **Verified** | Alembic at `0002_enable_rls_lockdown (head)`, `sslmode=require`, `pgconn.ssl_in_use=True`, `USERS=1`, `CATEGORIES=6`, `PRODUCTS=32`, `SALES=128`, `INVALID_*=0` |
| Frontend Unit & DOM E2E (`vitest run`) | `jsdom` with mocked `fetch` | **8 / 8 Passed** (`11.27s`) | `services.test.ts` (6) + `app-e2e.test.tsx` (2); see timing note below |
| Frontend Static Checks & Build | `oxlint`, `tsc -b`, `vite build` | **Passed** | `0 warnings / 0 errors` (`53` files); `3024` modules built in `2.68s` |
| Live Local Server HTTP Probes | `http://localhost:8000` & `http://localhost:5173` | **Passed** | `/health` `{"status":"ok","database":"connected"}`, `/api/docs` `200`, CORS `200`, Vite `/` `200` |
| Live Chrome Browser Interactive Walkthrough | Chrome DevTools MCP (`http://localhost:5173`) | **Not Executed (Blocked)** | `DevToolsActivePort` missing (`chrome://inspect/#remote-debugging` disabled); interactive UI walkthrough against live Postgres requires manual browser execution |

---

## 2. Backend & PostgreSQL Verification Details

### 2.1 Backend `pytest` Suite (`backend/tests/` — 7 / 7 Passed)
Executed via `.\backend\.venv\Scripts\python.exe -m pytest backend\tests -c backend\pytest.ini -v`:
1. `test_health_endpoint` — **Passed**
2. `test_auth_login_me_logout_and_unauthorized_access` — **Passed** (rejects unauthenticated `401` and invalid credentials `401`; verifies repeated login -> `/api/auth/me` -> logout -> `401` cycles across admin and employee sessions)
3. `test_role_permissions_admin_vs_employee` — **Passed** (`employee` blocked with `403` on `/api/users`, `POST /api/products`, pricing `PATCH`, `DELETE /api/products/{id}`, while allowed to read catalog and edit non-pricing fields)
4. `test_product_crud_validation_duplicate_sku_barcode_and_soft_delete` — **Passed** (`GET /api/products/barcode/{barcode}`, `409 DUPLICATE_SKU`, `409 DUPLICATE_BARCODE`, `422` validation, soft deactivation)
5. `test_negative_stock_prevention_on_inventory_adjust` — **Passed** (`409 NEGATIVE_STOCK` rejection, `+7` restock, `StockMovement` record)
6. `test_atomic_checkout_rollback_idempotency_historical_snapshots_and_dashboard` — **Passed** (inactive SKU rejection, partial-stock rollback, server-authoritative GST/totals/gross profit, `Idempotency-Key` replay, historical price snapshot preservation, `/api/dashboard/*`, `/api/inventory`, excessive discount rejection `400`, `/api/sales` search/filters)
7. `test_reset_admin_password_cli_updates_only_target_admin` (`test_reset_admin_password.py`) — **Passed** (verifies missing email rejection, non-admin rejection, password mismatch/short password rejection, Argon2 hash update on target admin only, zero changes to other users)

### 2.2 Isolated Real Supabase PostgreSQL Schema Verification
Because primary `public` business records must remain intact, a temporary PostgreSQL schema was created per run on the live Supabase PostgreSQL instance, exercised directly, and dropped via `DROP SCHEMA ... CASCADE`:
- **Concurrency & Locking (`pg_concurrency_test.py`)**:
  - `PG_ROLLBACK_PASS`: Cart with 2 items where item 2 exceeds stock rolled back cleanly (`stock_quantity` unchanged for both SKUs; `0` sales and `0` movements committed).
  - `PG_CONCURRENCY_PASS`: Two parallel threads submitted simultaneous checkouts requesting `qty=4` against `stock_quantity=5`; PostgreSQL row locking allowed exactly one checkout (`OK:INV-...`) and rejected the second (`ERR:INSUFFICIENT_STOCK`), leaving final stock at `1`.
  - `PG_IDEMPOTENCY_PASS`: Duplicate checkout with matching `idempotency_key` returned the same `sale.id` / `invoice_number` and deducted stock only once.
  - `PG_ADJUST_STOCK_PASS`: Verified `adjust_stock` row locking and negative-stock rejection on PostgreSQL.
- **Full HTTP API Integration on PostgreSQL (`pg_http_e2e.py`)**:
  - All 6 tests from `backend/tests/test_api.py` plus `test_fresh_client_persistence_after_refresh` (simulating a fresh browser reload client fetching persisted PostgreSQL `/api/auth/me`, `/api/sales`, and `/api/dashboard/summary`) **Passed (7 / 7)**.

### 2.3 Live Supabase Database Consistency & TLS
- **SSL/TLS**: `normalize_postgres_url` enforces `sslmode=require` and `prepare_threshold=None`; `pgconn.ssl_in_use` confirmed `True` (client-to-Supavisor Session Pooler TLS active; PostgreSQL `pg_stat_ssl` inside the pooler hop reported `{'ssl': False, 'version': None}`).
- **Schema & Seed Counts**:
  - 7 tables verified (`alembic_version`, `categories`, `products`, `sale_items`, `sales`, `stock_movements`, `users`), 7 FKs, 19 check constraints, 29 indexes.
  - Consistency query verified `USERS=1` (`ACTIVE_ADMINS=1`), `CATEGORIES=6`, `PRODUCTS=32` (`DEMO_PRODUCTS=32`), `SALES=128`, `SALE_ITEMS=297`, `STOCK_MOVEMENTS=29`, `INVALID_PRODUCTS=0`, `INVALID_MOVEMENTS=0`, `INVALID_SALES=0`, `LOW_STOCK_ACTIVE_PRODUCTS=10`.

---

## 3. PostgreSQL Row-Locking Compatibility Issue & Fix

### Issue Discovered
Running checkout against real PostgreSQL triggered:
```text
psycopg.errors.FeatureNotSupported: FOR UPDATE cannot be applied to the nullable side of an outer join
```
SQLite does not emit `FOR UPDATE` clauses, so SQLite-only tests did not surface this failure. In [`sale_service.py`](file:///c:/Users/HP/SmartRetail-AI/backend/app/services/sale_service.py) and [`inventory_service.py`](file:///c:/Users/HP/SmartRetail-AI/backend/app/services/inventory_service.py), `.options(joinedload(Product.category))` generated a `LEFT OUTER JOIN categories`, and `.with_for_update()` attempted to lock the entire joined result set.

### Implemented Fix
- Replaced `joinedload(Product.category)` with `selectinload(Product.category)` and switched `.with_for_update()` to `.with_for_update(of=Product)` in [`sale_service.py`](file:///c:/Users/HP/SmartRetail-AI/backend/app/services/sale_service.py#L105-L114) and [`inventory_service.py`](file:///c:/Users/HP/SmartRetail-AI/backend/app/services/inventory_service.py#L112-L114).
- Verified both `create_sale_checkout` and `adjust_stock` immediately afterwards against real Supabase PostgreSQL (`pg_concurrency_test.py` and `pg_http_e2e.py`).

---

## 4. Security Review

### 4.1 Supabase RLS & Public Database API Exposure
- **Initial Finding**: Querying `pg_tables` and `pg_roles` on Supabase showed `rowsecurity = False` on all 7 `public` tables (`users`, `categories`, `products`, `sales`, `sale_items`, `stock_movements`, `alembic_version`) and full `SELECT, INSERT, UPDATE, DELETE` grants on those tables for Supabase's PostgREST roles `anon` and `authenticated`. If the project's Supabase Data API URL and `anon` key were known, those tables would be exposed directly over PostgREST.
- **Remediation (`0002_enable_rls_lockdown`)**: Added and ran Alembic migration [`0002_enable_rls_lockdown.py`](file:///c:/Users/HP/SmartRetail-AI/backend/alembic/versions/0002_enable_rls_lockdown.py), which enables PostgreSQL Row Level Security (`ALTER TABLE ... ENABLE ROW LEVEL SECURITY`) with zero permissive policies and revokes `ALL` table privileges from `anon` and `authenticated` when present.
- **Post-Fix Verification**: Re-auditing Supabase confirmed `rowsecurity = True` on all 7 `public` tables, `PUBLIC_POLICIES = []`, `ROLE_GRANTS_anon = []`, `ROLE_GRANTS_authenticated = []`, while FastAPI (`current_user = postgres`, table owner with `rolbypassrls = True`) continues operating normally (`/health` `{"status":"ok","database":"connected"}`).

### 4.2 Authentication & Password Handling
- **Implemented**: Passwords are hashed with Argon2 (`argon2-cffi`); `POST /api/auth/login` sets a signed HS256 JWT (`smartretail_access_token`) in an `HttpOnly` cookie (`jwt_access_token_expire_minutes = 60` by default); `/api/auth/logout` deletes the cookie with matching `path`, `httponly`, `secure`, and `samesite` attributes.
- **Limitation**: Tokens are stateless JWTs without a server-side session table or `token_version` revocation check (`backend/app/dependencies/auth.py`). Password resets update `password_hash` immediately for future logins, while any pre-existing valid cookie remains valid until natural TTL expiry or explicit logout.
- **Credential Hygiene Fix**: During Git review, real database and JWT strings were found inside `backend/.env.example` (which had been ignored by `backend/.env.*`). `backend/.env.example` was sanitized back to placeholders before adding `!backend/.env.example` to `.gitignore`. Actual `backend/.env`, `frontend/.env.local`, and `backend/.venv/` remain excluded via `.gitignore`. **Operator recommendation**: rotate the Supabase DB password and `JWT_SECRET_KEY` if `backend/.env.example` was previously shared outside this workspace.

### 4.3 CSRF Protection
- **Current Mitigation**: Cookies use `SameSite=Lax` (`cookie_samesite = "lax"`), FastAPI CORS restricts origins to `http://localhost:5173,http://localhost:5175` (`allow_credentials=True`), and state-changing API endpoints require `application/json` request bodies (non-simple CORS preflighted requests in browsers).
- **Limitation**: No separate double-submit CSRF header token or explicit `Origin`/`Referer` middleware validation is enforced if `COOKIE_SAMESITE=none` is ever configured in cross-origin deployments.

### 4.4 Role-Based Authorization (RBAC)
- All data routes enforce `Depends(get_current_user)`; `/health` is the sole unauthenticated probe and `/api/docs` is disabled when `APP_ENV=production`.
- `require_admin` gates `GET/POST /api/users`, `POST /api/categories`, `POST /api/products`, `DELETE /api/products/{id}`, and pricing/`isActive` fields inside `PATCH /api/products/{id}` (`is_admin=current_user.role == "admin"`).

---

## 5. Frontend Verification & Remaining Browser Walkthrough

- **`oxlint src`**: **Passed** (`0 warnings`, `0 errors` across `53` files)
- **`tsc -b frontend\tsconfig.json`**: **Passed** (exit `0`)
- **`vitest run`**: **8 / 8 Passed** (`11.27s`, mocked HTTP in `jsdom`; one transient `1000ms` `findByRole` timeout occurred once earlier under parallel CPU contention and passed cleanly when run without concurrent suites)
- **`vite build`**: **Passed** (`3024` modules transformed, `dist/` built in `2.68s`)
- **Live Browser Status (`http://localhost:5173`)**: Automated browser driving via Chrome DevTools MCP could not attach (`Could not find DevToolsActivePort`), so live interactive UI testing (manual login with your reset password, product create/edit/barcode lookup, inventory adjust, POS checkout/receipt print, dashboard sync, and `Ctrl+F5` persistence in Chrome) remains to be walked through manually in Chrome.

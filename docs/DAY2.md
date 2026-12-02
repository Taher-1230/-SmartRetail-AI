# SmartRetail AI — Day 2 Backend & Integration Guide

## 1. Day 2 Scope & Implemented Architecture

Day 2 replaces the Day 1 client-side `localStorage` mock state with a **FastAPI + SQLAlchemy 2.x + Alembic + Supabase PostgreSQL** backend and integrates the React frontend via real HTTP requests.

### Key Architecture Decisions
1. **Authentication Flow (`HttpOnly` JWT Cookie + Argon2)**:
   - Passwords are hashed using `argon2-cffi` (`PasswordHasher`).
   - `POST /api/auth/login` verifies credentials and sets an `HttpOnly`, `SameSite=Lax` cookie (`smartretail_access_token`) containing a signed HS256 JWT with `sub`, `role`, `iat`, and `exp`.
   - `GET /api/auth/me` restores the active session across browser refreshes without storing sensitive tokens in `localStorage`.
   - Protected routes and API calls handle `401` responses globally by clearing client session state and redirecting to `/login`.
   - API clients/tests may also authenticate via `Authorization: Bearer <token>`.
2. **Role-Based Access Control (RBAC)**:
   - Roles are restricted to `admin` and `employee` (`CHECK (role IN ('admin', 'employee'))`).
   - Only `admin` users can list/create staff accounts (`/api/users`), create categories (`/api/categories`), create products (`POST /api/products`), change `purchasePrice` / `sellingPrice` / `isActive` on `PATCH /api/products/{id}`, or deactivate products (`DELETE /api/products/{id}`).
   - Unrestricted public admin registration is disabled; the initial admin is created securely via `backend/scripts/create_admin.py`.
3. **Atomic POS Checkout & Concurrency Safety**:
   - `POST /api/sales` processes all line items in a single SQL transaction, locking product rows in sorted UUID order (`SELECT ... FOR UPDATE` on PostgreSQL) to prevent deadlocks and overselling.
   - Server ignores client-supplied prices/totals, rejects inactive products or insufficient stock, computes `Decimal` (`NUMERIC(12, 2)`) totals and GST, snapshots `unit_purchase_cost` and `unit_selling_price` in `sale_items`, deducts stock, logs `SALE` rows in `stock_movements`, and rolls back completely if any step fails.
   - `Idempotency-Key` header (`sales.idempotency_key` unique index) prevents duplicate charges or double stock deductions on retries.
4. **Gross Profit vs. Net Profit**:
   - Dashboard analytics compute **Gross Profit** (`net_pre_tax_revenue - sum(unit_purchase_cost * quantity)`) from historical `sale_items` snapshots and explicitly distinguish it from Net Profit (which would deduct rent, payroll, and utilities not tracked in Day 2).
5. **Frontend Integration**:
   - Removed `localStorage` mock data and `frontend/src/data/mockData.ts`.
   - `localStorage` now retains only non-sensitive UI/receipt display preferences (`storageService.ts`).
   - API errors are surfaced directly to the user with retry actions — never silently falling back to mock data.
   - The AI Intelligence page remains explicitly labeled as **simulated Day 1–2 demo heuristics** until ML pipelines are built in Days 3–4.

---

## 2. Setup & Run Commands

### Backend Setup (`backend/`)
```powershell
cd backend

# 1. Create virtual environment & install dependencies
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 2. Configure Supabase Session Pooler & JWT secret locally
Copy-Item .env.example .env
# Edit backend/.env to set DATABASE_URL and JWT_SECRET_KEY

# 3. Run Alembic schema migrations
.\.venv\Scripts\python.exe -m alembic upgrade head

# 4. Create initial admin account (reads env vars or prompts interactively)
.\.venv\Scripts\python.exe scripts/create_admin.py

# 5. Seed demonstration categories, 32 products, and 90 days of demo sales
.\.venv\Scripts\python.exe scripts/seed_demo_data.py

# 6. Start FastAPI development server
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

### Frontend Setup (`frontend/`)
```powershell
cd frontend
Copy-Item .env.example .env.local
npm install
npm run dev
```

### Automated Verification Commands
```powershell
# Backend isolated Pytest suite (uses isolated in-memory SQLite, never touches primary DB)
backend\.venv\Scripts\python.exe -m pytest backend\tests -c backend\pytest.ini -v

# Frontend tests, lint, type-check, and production build
npm --prefix frontend test
npm --prefix frontend run lint
npm --prefix frontend run build
```

---

## 3. Remaining Limitations (End of Day 2)
- **Database Migration & Security Lockdown (`0002_enable_rls_lockdown`)**: Both `0001_initial_schema` and `0002_enable_rls_lockdown` (PostgreSQL RLS enabled across all 7 tables + `anon`/`authenticated` Data API privileges revoked) have been applied to the Supabase PostgreSQL database (`create_admin.py` + `seed_demo_data.py` executed locally). `backend/scripts/reset_admin_password.py` is available for password resets without exposing credentials.
- **Stateless JWT & CSRF Model**: Auth uses stateless HS256 JWTs in `HttpOnly`, `SameSite=Lax` cookies (`60`-minute default TTL) with explicit `CORS` origin whitelisting, without a server-side token revocation table or separate double-submit CSRF header.
- **Simulated AI Intelligence**: `AiIntelligencePage` still computes forecasts and market basket pairings heuristically from live database records; real ML training (Prophet/LightGBM + Apriori) starts on Day 3–4.
- **Store Settings Persistence**: Business/receipt header text (`SettingsPage`) remains stored in browser `localStorage` as non-sensitive UI preferences; core operational entities (`users`, `categories`, `products`, `sales`, `stock_movements`) live in PostgreSQL.
- **Payment Recording Only**: Cash, UPI, and Card selections record payment mode metadata without external payment gateway settlement.

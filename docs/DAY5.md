# SmartRetail — Day 5: Complete Offline Retail Management Software

**Branch:** `feature/day5-offline-desktop`  
**Desktop Version:** `0.2.1` (`SmartRetail-Setup-0.2.1.exe`, Windows x64)  
**Focus:** Offline-first SQLite retail persistence, dual-dialect integer minor-unit financial precision, 5-step onboarding wizard, Windows DPAPI + recovery-code security, isolated Demo Mode, SQLite Online Backup snapshots, and staged atomic restore.

---

## 1. Key Deliverables

### Offline SQLite Persistence & Concurrency (`backend/app/database.py`, `alembic/versions/0005_day5_sqlite_and_offline_ops.py`)
- Packaged Windows builds resolve offline SQLite paths automatically inside `%LOCALAPPDATA%\SmartRetail\{bucket}\` (`smartretail.db` for production; `demo/data/smartretail_demo.db` for isolated demo mode) while preserving PostgreSQL web support whenever `DATABASE_URL` is configured.
- Applies `PRAGMA foreign_keys = ON`, `PRAGMA busy_timeout = 5000`, `PRAGMA temp_store = MEMORY`, `PRAGMA synchronous = FULL`, and `PRAGMA journal_mode = WAL` on file-backed SQLite connections.
- Wraps all mutating service/router transactions in explicit `BEGIN IMMEDIATE` via `run_in_write_transaction` (with bounded retry/backoff on transient locks and `after_flush` guards against non-immediate writes).
- Migration `0005` uses Alembic batch operations (`render_as_batch=True`), converts any pre-existing rupee/rate records to integers once via `Decimal` (`typeof(...) = 'integer'` CHECKs), normalizes 36-char hyphenated UUID strings to 32-char hex in SQLite, restores `stock_movements` foreign keys + `uq_purchases_supplier_invoice_nonempty`, and validates `PRAGMA integrity_check` and `PRAGMA foreign_key_check`.

### Dual-Dialect Financial Precision (`backend/app/utils/money.py`, `docs/FINANCIAL_PRECISION.md`)
- `ExactMoney` (`INTEGER × 100` paise on SQLite / `NUMERIC(12, 2)` on PG), `ExactWacCost` (`INTEGER × 10,000` sub-paise on SQLite / `NUMERIC(14, 4)` on PG), and `ExactRate` (`INTEGER × 100` basis points on SQLite / `NUMERIC(5, 2)` on PG).
- Binary `float` values are strictly rejected (`TypeError`), preventing rounding drift and guaranteeing exact **paise-identical parity** between PostgreSQL and SQLite across billing, discounts, Weighted Average Cost, GST, sales returns, and dashboards.

### First-Time Onboarding & Missing/Damaged DB Guard (`sqlite_bootstrap.py`, `setup_service.py`, `SetupWizardScreen.tsx`, `RecoveryScreen.tsx`)
- Pre-migration hot backup before running schema upgrades.
- Sentinel tracking (`db-state.json`) refuses to overwrite missing or corrupted production databases with blank schemas; instead launches `RecoveryScreen`.
- Fresh production installs boot cleanly into a 5-step **Offline Store Setup Wizard** (Real Store vs. Demo Mode vs. Restore Backup; zero-fake-data Business & Tax form with GST OFF by default; Print/Barcode/Auto-Backup preferences; Admin account creation; one-time `SR-XXXX-XXXX-XXXX-XXXX` recovery code display & acknowledgement).

### Offline Authentication, Windows DPAPI & Session Integrity (`desktop/src/app-paths.ts`, `backend/app/routers/auth.py`)
- JWT signing secrets are persisted per environment using Electron `safeStorage` (Windows DPAPI: `jwt-secret-production.dpapi`, `jwt-secret-demo.dpapi`); packaged builds fail closed when DPAPI is unavailable.
- Rate-limited login (`10 / 5 min`) and offline recovery-code password reset (`5 / 15 min`), non-enumerating recovery failure responses, single-use rotating recovery codes, and `token_version` invalidation across password changes, resets, and restores.

### Backup, Verification & Exclusive Atomic Restore (`backup_service.py`, `desktop/src/ipc-handlers.ts`, `SettingsBackupCard.tsx`)
- Uses SQLite Online Backup API (`sqlite3.Connection.backup()`) with SHA-256 verification sidecars, record counts, daily catch-up backups on launch, retention pruning, and optional external folder mirroring.
- Desktop exclusive restore stops local FastAPI via `POST /_internal/shutdown`, clears auth cookies, creates a `PRE_RESTORE_SAFETY` snapshot, performs staged atomic replacement (`restore-pending.json` crash recovery), and restarts cleanly.

---

## 2. Architecture & User Guides

- [docs/SQLITE_ARCHITECTURE.md](SQLITE_ARCHITECTURE.md)
- [docs/FINANCIAL_PRECISION.md](FINANCIAL_PRECISION.md)
- [docs/BACKUP_RESTORE_GUIDE.md](BACKUP_RESTORE_GUIDE.md)
- [docs/FIRST_TIME_SETUP_GUIDE.md](FIRST_TIME_SETUP_GUIDE.md)
- [docs/DATABASE_SCHEMA.md](DATABASE_SCHEMA.md)
- [docs/API_CONTRACT.md](API_CONTRACT.md)
- [docs/DESKTOP_BUILD_GUIDE.md](DESKTOP_BUILD_GUIDE.md)
- [docs/DAY5_TEST_REPORT.md](DAY5_TEST_REPORT.md)

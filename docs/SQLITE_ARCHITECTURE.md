# SmartRetail — Offline SQLite Architecture (Day 5)

SmartRetail Desktop (`v0.2.2`) runs locally on Windows 10/11 (x64) without internet access or external cloud dependencies by pairing the Electron 45 shell and local FastAPI engine with an embedded SQLite 3 database (`3.50.4`).

---

## 1. Environment & Data Isolation

All writable files reside inside `%LOCALAPPDATA%\SmartRetail\{bucket}\` (`desktop/src/app-paths.ts`, `backend/app/utils/app_paths.py`):

| Bucket | Trigger | Production DB | Isolated Demo DB |
| --- | --- | --- | --- |
| `app` | Packaged Windows desktop (`app.isPackaged === true`) | `%LOCALAPPDATA%\SmartRetail\app\data\smartretail.db` | `%LOCALAPPDATA%\SmartRetail\app\demo\data\smartretail_demo.db` |
| `dev` | Unpackaged desktop/CLI dev | `%LOCALAPPDATA%\SmartRetail\dev\data\smartretail.db` | `%LOCALAPPDATA%\SmartRetail\dev\demo\data\smartretail_demo.db` |
| `test` | `APP_ENV=test` / Vitest (`NODE_ENV=test`) | `%LOCALAPPDATA%\SmartRetail\test\...` (unit tests use isolated temp dirs or `:memory:`) | Isolated temp / `demo/` dir |

- Active environment selection (`production` vs `demo`) is persisted in `config/active-env.json` and passed to FastAPI via `SMARTRETAIL_ACTIVE_ENV`.
- Real Store and Demo Mode use separate SQLite databases and separate backup, staging, and export folders. They use per-environment Windows DPAPI signing secrets. Demo Mode uses managed SQLite even when Real Store has an explicit database URL. Runtime diagnostic logs use the bucket's base `logs/` folder.

---

## 2. SQLite Pragmas, WAL Mode & Connection Lifecycle (`backend/app/database.py`)

Every SQLite connection applies the following configuration on connect:

```sql
PRAGMA foreign_keys = ON;
PRAGMA busy_timeout = 5000;
PRAGMA temp_store = MEMORY;
PRAGMA synchronous = FULL;
PRAGMA journal_mode = WAL; -- applied on file-backed connections
```

- **Driver Behavior:** `sqlite3` is configured with `isolation_level=None` (manual transaction boundaries via SQLAlchemy `begin` event hook) so Python `sqlite3` never implicitly starts stale `DEFERRED` locks before writes.
- **Explicit Write Transactions (`BEGIN IMMEDIATE`):**
  - `_immediate_engines` (`WeakSet` per engine instance) and `run_in_write_transaction(db, fn)` wrap mutating operations in `BEGIN IMMEDIATE` so concurrent writers serialize deterministically without `SQLITE_BUSY` mid-transaction deadlocks.
  - Bounded exponential backoff retries (`OperationalError` `"database is locked"` / `"database is busy"`) handle brief multi-request bursts up to `MAX_WRITE_RETRIES = 4`.
  - The write helper refuses to start if the session has pending ORM changes or an uncommitted ORM flush.
- **Single-User Offline Session Auth & DPAPI:**
  - JWT signing secrets are generated per environment via CSPRNG and encrypted at rest using Electron `safeStorage` (Windows DPAPI).
  - Packaged production builds **fail closed** if DPAPI encryption is unavailable rather than falling back to plaintext storage.
  - `backend/app/dependencies/auth.py` validates JWT claims (`tv` / `token_version` + `env`) cleanly and uses `get_current_claims` + `revalidate_actor` inside `BEGIN IMMEDIATE` transactions.

---

## 3. Schema Parity & Versioned Migration `0005`

- Existing PostgreSQL migrations `0001`–`0004` remain untouched (`README.md`, `backend/alembic/versions/`).
- Migration `0005_day5_sqlite_and_offline_ops.py`:
  1. Uses Alembic batch table operations (`render_as_batch=True` in `backend/alembic/env.py`) for SQLite compatibility.
  2. Normalizes any 36-character hyphenated UUID strings in SQLite `CHAR(32)` columns to 32-character hex (`_norm_uuid`) for SQLAlchemy `Uuid(as_uuid=True)` parity.
  3. Explicitly converts any existing monetary/rate values via Python `Decimal` once (idempotently gated on `schema_version` / pre-`0005` revision so rupees/rates are never double-scaled to paise).
  4. Rebuilds/attaches missing SQLite `FOREIGN KEY` constraints (`stock_movements` → `sales`, `purchases`, `sales_returns`), `CHECK` constraints (`typeof(...) = 'integer'` and numeric bounds), and partial unique index `uq_purchases_supplier_invoice_nonempty`.
  5. Adds `setup_completed`, `setup_mode`, `state_name`, `default_barcode_size`, `auto_backup_enabled`, `backup_retention_count`, `custom_backup_dir`, `last_backup_at`, `db_instance_id` on `store_settings`, and `token_version`, `recovery_code_hash`, `recovery_code_generated_at` on `users`.
  6. Runs `PRAGMA integrity_check` and `PRAGMA foreign_key_check` after upgrade.

---

## 4. Startup Integrity & Anti-Overwrite Guard (`sqlite_bootstrap.py`)

SmartRetail records an initialization sentinel in `db-state.json` (`db_instance_id`, `schema_version`, `setup_completed`).

- **Fresh First Launch:** `db_file` does not exist and no active sentinel exists → creates SQLite DB, runs `alembic upgrade head` (`0005`), checks integrity, and returns `database_status = "needs_setup"` for `production` (launching the 5-step Setup Wizard) or seeds isolated sample data when `active_env == "demo"` (`database_status = "ready"`).
- **Pre-Migration Backup:** Whenever an existing SQLite DB is behind `head`, SmartRetail captures a hot SQLite Online Backup snapshot in `backups/` **before** invoking Alembic migrations.
- **Missing or Corrupted Database Protection:** If `db-state.json` indicates the store was previously initialized (`setup_completed = true`), or if `PRAGMA quick_check` / `foreign_key_check` fails, SmartRetail **refuses to recreate a blank database** and transitions directly to `database_status = "recovery_required"`, rendering the **RecoveryScreen** with verified AppData backups and external `.db` restore support.
- **Interrupted Restore Recovery (`restore-pending.json`):** Startup claims the managed ledger lock and reconciles `config/restore-pending.json` before opening SQLite engines. It uses verified digests to identify a preserved original or installed candidate. See the [restore state machine](BACKUP_RESTORE_GUIDE.md).

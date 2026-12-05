# SmartRetail engineering guide

SmartRetail is Janta Creation's offline-first retail application. Day 5 is the Windows offline v0.2.2 baseline and Day 6 is the v0.3.0 finance baseline. Keep Day 7 release-candidate work on the approved feature branch while operator acceptance is pending. Machine learning and cloud synchronization are deferred.

## Repository map

| Area | Responsibility |
| --- | --- |
| `frontend/` | React, TypeScript, Vite, Tailwind, React Router, and the retail screens. `src/services/apiClient.ts` owns API requests and session handling. `src/components/desktop/DesktopGate.tsx` selects setup, recovery, or the authenticated app using the Electron runtime bridge. Recharts handles reports, JsBarcode renders barcode previews, and jsPDF supports PDF export. |
| `backend/` | FastAPI routers, Pydantic schemas, SQLAlchemy models, and service-layer business rules. `app/database.py` owns engine selection, sessions, and write transactions. `alembic/versions/` is the versioned schema for SQLite and PostgreSQL. |
| `desktop/` | Electron Main manages the loopback API process, local UI server, native dialogs, printing, and a typed IPC allowlist. The preload exports the bridge to the sandboxed renderer. Keep Main and renderer responsibilities separate. |
| `scripts/` | Windows development, PyInstaller backend freezing, and Electron Builder NSIS installer packaging. |
| `docs/` | API and schema reference, workflow guides, and verification reports. Use `docs/DAY7_TEST_REPORT.md` and `docs/DAY7_MANUAL_ACCEPTANCE.md` for release evidence and outstanding acceptance. |
| `ml/` | Deferred machine learning scope. Business Insights uses actual SQL data. |

Web mode uses PostgreSQL via `DATABASE_URL` and psycopg. Packaged Real Store mode defaults to managed local SQLite. Desktop Demo Mode always uses a separate managed SQLite database, even when Real Store has an explicit database override. The normal roots are `%LOCALAPPDATA%\SmartRetail\app` for installed builds and `%LOCALAPPDATA%\SmartRetail\dev` for unpackaged builds. Managed Real Store data is in `data\smartretail.db` and demo data in `demo\data\smartretail_demo.db`. Database backups and staging stay within their respective environments. JWT signing keys are stored separately using Windows DPAPI.

## Development on Windows

Run from the repository root in PowerShell. The Day 5 regression environment uses Python 3.14.3 and Node 24.14.0. Use the lockfiles for Node installs and a virtual environment for Python.

```powershell
py -3.14 -m venv backend\.venv
& '.\backend\.venv\Scripts\python.exe' -m pip install -r backend\requirements.txt
npm.cmd --prefix frontend ci
npm.cmd --prefix desktop ci
```

For offline desktop development, use a fresh data directory. This command scopes the overrides to the child PowerShell process.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -Command {
  $env:SMARTRETAIL_IGNORE_DOTENV = '1'
  $env:SMARTRETAIL_DATABASE_URL = ''
  $env:SMARTRETAIL_DATA_DIR = Join-Path ([System.IO.Path]::GetTempPath()) ("SmartRetail-dev-" + [guid]::NewGuid().ToString('N'))
  & .\scripts\dev-desktop.ps1
}
```

For web development, provision a disposable PostgreSQL database. Create an untracked `backend/.env` using `backend/.env.example` and configure the development URL, a strong local JWT secret, and the permitted frontend origin. From `backend/`, use `.\.venv\Scripts\python.exe -m alembic heads` to inspect revisions. After confirming the target is the disposable database, run `.\.venv\Scripts\python.exe -m alembic upgrade head` and `.\.venv\Scripts\python.exe -m scripts.create_admin`. Start the API with `.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000`. Start the React dev server from the root with `npm.cmd --prefix frontend run dev`. Keep `VITE_API_BASE_URL` public and align the served origin with `CORS_ORIGINS`.

## Regression checks

Run from the root. Day 6 was verified with pytest 9.2.0. Pytest uses in-memory SQLite and temporary file-backed SQLite. It also tests PostgreSQL schema guards. The frontend runs Vitest with jsdom and mocked HTTP. The desktop Vitest suite runs in Node.

```powershell
powershell -NoProfile -Command {
  $env:APP_ENV = 'test'
  $env:DATABASE_URL = 'sqlite+pysqlite:///:memory:'
  $env:SMARTRETAIL_IGNORE_DOTENV = '1'
  $env:SMARTRETAIL_DESKTOP_MODE = '0'
  $env:SMARTRETAIL_ACTIVE_ENV = 'production'
  & '.\backend\.venv\Scripts\python.exe' -B -m pytest backend/tests -c backend/pytest.ini -p no:cacheprovider -ra
  exit $LASTEXITCODE
}
npm.cmd --prefix frontend run lint
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run build
npm.cmd --prefix desktop run lint
npm.cmd --prefix desktop test
npm.cmd --prefix desktop run build
git diff --check
```

Use a disposable database for live PostgreSQL coverage. For tests that use PostgreSQL schemas, use `backend/tests/pg_isolation.py`, bind `search_path` on every connection, and assert `current_schema()` before DDL or DML. Use a generated `tmp_*` schema in the disposable database. A passing SQLite suite and schema-guard tests alone provide no live PostgreSQL parity evidence. Include the checkout, purchase, or return regression that exercises any change affecting money, inventory, or locking.

## Packaging

```powershell
py -3.14 -m venv backend\.venv-pack
& '.\backend\.venv-pack\Scripts\python.exe' -m pip install -r backend\requirements-pack.txt
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build-desktop.ps1
```

The script writes to `frontend/dist/`, `backend/dist/smartretail-backend/`, `desktop/dist/`, and `desktop/dist-installer/`. It refreshes generated bundles and retains versioned installers. The NSIS x64 installer and SHA-256 sidecar are release artifacts. Verify that the packaged resource trees exclude local configuration, logs, tests, backups, and database files. Exercise the packaged application with a fresh root or isolated Windows account. Preserve AppData on upgrade and uninstall.

Use `scripts/build-desktop.ps1 -OutputDirectory <absolute ignored build directory>` when building independently of another unpacked application. Windows can lock resources while the application is open. For packaged verification use [tests/README.md](tests/README.md). For manual acceptance use the [isolated launcher](scripts/start-day7-acceptance.ps1) with the relevant SmartRetail executable and verify its printed data directory before entering fixtures.

## Coding conventions

- Reuse the router, schema, model, and service structure. Enforce validation and permissions in the backend. Keep API JSON aliases and error codes compatible with existing callers.
- Keep React screens and shared components typed. Route HTTP and native operations through the existing API client and desktop bridge. Keep session cookies HTTP-only and browser storage limited to non-sensitive preferences.
- Use Argon2 for passwords and recovery-code hashes. Preserve role and token-version revalidation, cookie-based CSRF checks, and employee cost and profit masking. Protect desktop secrets with DPAPI and keep the launch token in Main and FastAPI. Preserve loopback binding, HMAC health verification, strict renderer security settings, the IPC allowlist, and renderer origin validation. Privileged native operations also require the appropriate signed-in role when the store is ready.
- Acquire the financial settings row lock before document and stock locks for new financial operations. Commit the business record, journal postings, allocations, and idempotency result together. Post corrections as linked reversals and preserve reconciliation evidence.
- Preserve checkout and return idempotency keys. Use `run_in_write_transaction` for atomic changes to the ledger, inventory, costs, and document counters. Preserve stable lock ordering and `SELECT … FOR UPDATE` on PostgreSQL, and `BEGIN IMMEDIATE` with bounded lock retries on SQLite. Keep irreversible side effects outside retriable transaction callbacks.

## Money and database safety

- Python business calculations use `Decimal` with `ROUND_HALF_UP`. Use `q2` for paise and `q4` for weighted average unit cost. Pass exact decimal, string, or integer values to persistence boundaries. Use server-computed totals for sales, returns, discounts, GST, and stock valuation.
- Reuse `ExactMoney` for integer paise, `ExactWacCost` for integer units of ₹0.0001, and `ExactRate` for integer basis points in SQLite. PostgreSQL stores the corresponding bounded `NUMERIC` values. For SQLite SQL aggregates, use raw integer expressions and scale the result exactly once with the helpers in `app/utils/money.py`. Preserve invoice snapshots, rounding remainders, return netting, and historical COGS.
- Use Asia/Kolkata for business dates and UTC for stored timestamps. Select a date range with an inclusive local start and exclusive next-day boundary. Label journal-only periods and disclose historical invoice counts and unverified purchase balances on screen and in exported reports.
- Never delete, reset, seed, migrate, or load test data into a business database. Use synthetic fixtures, temporary AppData roots, and a disposable PostgreSQL database. Confirm the target of scripts that seed data, create accounts, run migrations, or restore backups.
- Add incremental Alembic revisions and preserve existing rows, constraints, foreign keys, counters, and idempotency keys. Check upgrades from an existing ledger and from an empty database for both supported dialects when changing shared schema.
- Keep SQLite foreign-key checks, WAL, and the missing or corrupt ledger guard. Use the SQLite Online Backup API for a consistent snapshot. A restore must validate the staged snapshot and its environment and database identity, keep a verified pre-restore snapshot, and exclude concurrent writers before any swap. Treat backups, metadata, and recovery codes as sensitive store data.

## Git workflow

- Check the current branch, status, upstream, and recent history before making changes. Preserve the user's edits and keep commits scoped. Use a `codex/` prefix for newly created branches unless the user names a different branch.
- Keep local environment files, passwords, JWTs, recovery codes, database and journal files, backups, AppData, and installer binaries out of Git. Keep template values in `.env.example` files. Audit the proposed commit and reachable history for sensitive paths and content without printing secret values.
- Record test counts, warnings, and acceptance gaps. Confirm the remote base, ensure the required checks pass, and resolve release-blocking data safety and security findings before merging. Push the agreed target branch via a normal non-force push. Verify the remote commit and a clean worktree after the merge.

### Managed ledger restore

The desktop backend owns `data/ledger.lock` before initializing or opening a managed ledger. HTTP restores must close their tracked authorization session before claiming the maintenance gate. Native restores use a graceful backend exit and a single-use backend permit bound to the launch, environment, selected file, and checksum. The offline recovery route requires administrator credentials from a verified backup. A valid current store can only receive its own ledger.

Migrate supported v0.2.2 backups on detached copies. The original backup checksum binds restore authorization and the detached copy's post-migration checksum binds the replacement. Keep the restore progress file, candidate, and safety snapshot consistent across crashes. Use SQLite to checkpoint WAL and leave uncertain sidecars in place. Compare durable digests before reconciling any interrupted swap. Rotate the persisted session epoch before replacing the database. The [restore state machine](docs/BACKUP_RESTORE_GUIDE.md) documents the ordering.

For live PostgreSQL parity, use `backend/tests/test_postgresql_sqlite_parity.py` with `SMARTRETAIL_PARITY_PG_URL` set to a dedicated loopback database created solely for the test. The database name must match `smartretail_parity_<12 hex digits>` and the role must be `smartretail_test`. The suite checks a generated schema and compares exact Decimal totals. Use the [Day 6 test report](docs/DAY6_TEST_REPORT.md) and the packaged smoke command in [tests/README.md](tests/README.md).

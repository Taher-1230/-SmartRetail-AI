# SmartRetail Day 5 verification report

- **Review date** 2026-12-04
- **Checked-out branch** `feature/day5-offline-desktop`
- **Original Day 5 implementation** `3410f789d6fcf0b71c539cd331ef6905ea9760ed`
- **Installed build reported by the user** `SmartRetail-Setup-0.2.1.exe`

**Merge decision: held.** All checked-in regression suites pass on the corrected source. The HTTP restore failure and the desktop restore authorization and recovery gaps below leave Day 5 unready to merge.

## Regression results on the corrected source

Windows x64, Python 3.14.3, SQLite 3.50.4, Node 24.14.0, npm 11.9.0.

| Check | Observed result | Scope |
| --- | --- | --- |
| Backend Pytest | **31 passed**, 18 deprecation warnings | HTTP and role permissions, checkout and return idempotency, tax, WAC, CSV/XLSX, migration `0004 → 0005`, file-backed concurrency, offline setup and recovery, demo isolation with a database override, snapshots and service-level restore. |
| Frontend Vitest | **20 passed** across two files | jsdom with mocked FastAPI, including POS, role controls, initial setup, recovery screen, and demo switching. |
| Frontend lint and build | **Passed** | Oxlint and `tsc -b` exited 0. Vite built the application and warned that the largest minified chunk was 1,712 kB. |
| Desktop Vitest | **9 passed** | Node-based tests for CSP refresh, loopback security, IPC origin validation, DPAPI behavior with mocks, paths, and print payloads. |
| Desktop TypeScript lint and build | **Passed** | `tsc --noEmit` and compilation both exited 0. |
| Separate authenticated HTTP restore check | **Failed** with `503 DRAIN_TIMEOUT` | On a temporary file-backed ledger, setup and snapshot creation succeeded. The restore request waited for its own tracked database dependency. |

The isolated SQLite purchase → sale → resellable return test verified ₹3,000.00 net revenue, ₹1,000.00 gross profit, 18 units remaining, and ₹18,000.00 stock cost. This review exercised in-memory and temporary file-backed SQLite. The PostgreSQL schema guards ran, and a live PostgreSQL migration and parity rerun remain pending. The previous Day 5 report recorded an isolated PostgreSQL comparison and packaged executable smoke tests for the original implementation.

The backend warnings came from Starlette's TestClient, Alembic's missing `path_separator` configuration, and SQLite's deprecated default datetime adapter. Command lines and data isolation instructions are in [AGENTS.md](../AGENTS.md).

## Corrections verified in this review

- Desktop Demo Mode uses its own managed SQLite database even when Real Store specifies a database URL. Desktop Main removes the configured URL and suppresses dotenv loading in the demo child process.
- First-time setup is limited to the managed offline Real Store and records the environment from runtime settings. Startup status reads reuse the desktop startup result and reflect completed setup. Business API calls are blocked during database recovery, and a corrupt initialization marker with a missing ledger leads to recovery.
- Cookie-authenticated mutations retain CSRF checks when a bearer header is present. Backup creation requires the current administrator role and session version.
- Git ignore coverage now includes copied installers, database journals and restore sidecars, and local environment overrides.

## Findings that prevent a merge

| Finding | Evidence and impact |
| --- | --- |
| HTTP restore stalls during maintenance drain | `POST /api/backups/restore` returns `503 DRAIN_TIMEOUT` on a disposable ledger. The request's `get_db` dependency stays tracked until the handler returns. The service-level restore in Pytest follows a separate path. [HTTP handler](../backend/app/routers/backups.py) and [maintenance tracking](../backend/app/database.py) |
| Native restore requires a stronger authorization and database identity check | The IPC handler validates the renderer origin and confirmation text. It has no administrator check for a ready ledger. The maintenance CLI passes no expected database instance ID, so the service's cross-instance confirmation guard lacks the target ID. Pre-login recovery also uses this IPC path. [IPC handler](../desktop/src/ipc-handlers.ts) and [maintenance CLI](../backend/desktop_entry.py) |
| Interrupted restore needs a WAL-safe reconciliation test | Startup can replace the database with the staged file while old `-wal` or `-shm` sidecars still exist. The automated suite exercises a successful swap. It does not cover interruption between renaming the old file and removing its sidecars. [Startup reconciliation](../backend/app/services/sqlite_bootstrap.py) and [restore service](../backend/app/services/backup_service.py) |

The desktop npm audit reported 13 affected packages, including 4 high and 2 critical results across runtime, test, and packaging dependencies. The locked Electron runtime is `35.7.5` and was flagged as high severity. Zod was also flagged as high severity. Vitest and tinypool accounted for the critical entries. The frontend production-dependency audit returned zero findings.

Automatic backup runs as a catch-up check on launch. A desktop session left open across days has no periodic backup scheduler in this version.

## Installer and Git evidence

- Existing installer `SmartRetail-Setup-0.2.1.exe` is 118,278,114 bytes. Its SHA-256 matches its sidecar and the original report: `04a14d55ac0a8d15bef9662293867d90138c2583316f6a2e47041ac029f81ac3`. Authenticode reported `NotSigned`. The unpacked resource tree passed a filename check for private configuration, databases, logs, backups, and test files.
- The installer belongs to the earlier Day 5 source. A fresh PyInstaller and NSIS build and packaged GUI run of the corrected source remain pending.
- The Git index and reachable history passed the sensitive-path and credential-pattern audit. Matched values were public demo/test fixtures or placeholders. The review used temporary test ledgers and left business databases untouched.
- GitHub `origin/main` and the remote `feature/day5-offline-sqlite` both pointed to `658c0ead05f882a80ab7120191687926e1302715` at review. The local `feature/day5-offline-desktop` branch had no matching branch on the configured remote.

## Manual evidence and Day 7

The user confirmed installation, Demo Mode login, environment switching, product creation, barcode generation, and purchase management in Windows installer `0.2.1`.

Day 7 acceptance is pending for clean install and upgrade with offline restart persistence, real-store onboarding and recovery-code handling, complete POS checkout and returns, backup and interrupted-restore recovery, thermal and A4 printing and labels, and physical USB scanner operation. Use disposable test ledgers for restore and failure-path verification. Day 6 remains pending the Day 5 merge decision.

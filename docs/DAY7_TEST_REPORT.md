# SmartRetail Day 7 Verification Report

Verified on 5 December 2026 on branch `feature/day7-release` for Windows x64 release candidate **1.0.0-rc.1**. Verification used in-memory and file-backed SQLite databases, an isolated loopback PostgreSQL 17.12 instance, disposable AppData profiles, and the packaged `build\day7-rc1\win-unpacked` desktop bundle.

## Automated Regression Summary

| Suite | Scope & Environment | Result | Notes |
| --- | --- | --- | --- |
| Backend SQLite suite | `pytest backend/tests` (Python 3.14.3, pytest 9.2.0) | **82 passed, 2 skipped** | The 2 skips are `test_postgresql_sqlite_parity.py`, which runs explicitly when `SMARTRETAIL_PARITY_PG_URL` is configured. |
| Live PostgreSQL 17.12 parity | `pytest backend/tests/test_postgresql_sqlite_parity.py` (`day5`, `day6-acceptance`) | **2 passed** | Ephemeral loopback PG 17.12 cluster (`smartretail_parity_<12hex>` owned by `smartretail_test`), dropped immediately after run. Exact paise/unit/COGS parity with SQLite. |
| Frontend lint | `npm.cmd --prefix frontend run lint` (`oxlint src`, 97 files) | **Passed (0 warnings, 0 errors)** | Clean. |
| Frontend tests | `npm.cmd --prefix frontend test` (`vitest run`) | **21 passed** | `services.test.ts` (12) + `app-e2e.test.tsx` (9). |
| Frontend build | `npm.cmd --prefix frontend run build` (`tsc -b && vite build`) | **Passed** | Produced `frontend/dist/`. |
| Desktop lint & build | `npm.cmd --prefix desktop run lint` & `run build` | **Passed** | `tsc -p tsconfig.json --noEmit` & emit succeeded cleanly. |
| Desktop tests | `npm.cmd --prefix desktop test` (`vitest run`) | **16 passed** | `restore.test.ts` (7) + `desktop.test.ts` (9). |
| Print & PDF smoke | `tests/day7_print_smoke.cjs` via Electron 45.6.1 | **Passed (6 PDFs)** | Generated `invoice-58MM.pdf` (42,628 B), `invoice-80MM.pdf` (43,709 B), `invoice-A4.pdf` (47,962 B), `labels-40x25.pdf` (34,397 B), `labels-50x25.pdf` (34,851 B), `labels-A4.pdf` (34,105 B). |
| Packaged smoke & v0.2.2 upgrade | `tests/packaged_desktop_smoke.py --unpacked build\day7-rc1\win-unpacked` | **Passed** | Verified with extracted v0.2.2 backend: health proof, financial posting, authenticated restore, session revocation, actual v0.2.2 ledger upgrade, Real/Demo isolation, native & HTTP restore, SQLite integrity, graceful close (`1,145 ms`). |
| Packaged UI acceptance (`1366x768`) | `tests/day7_desktop_acceptance.py --unpacked build\day7-rc1\win-unpacked` | **Passed** | Covered setup wizard + `SR-` recovery code, categories, product + Code 128 barcode, supplier + purchase receipt, cash register open/close (`-₹50.00` variance), `F2`/keyboard barcode scan POS checkout, customers, expenses, financial report assertions + CSV/PDF export downloads, all route overflow checks (`scrollWidth <= 1367`), manual backup snapshot, single-instance guard, Demo/employee `403` RBAC guards, restart persistence, and missing/corrupt ledger recovery screens. Graceful closes `1,015–1,573 ms`. |
| Performance benchmarks | `tests/day7_benchmark.py --unpacked build\day7-rc1\win-unpacked` | **Passed (1k / 5k / 10k)** | See [Performance Report](PERFORMANCE_REPORT.md). |
| Diff hygiene | `git diff --check` | **Passed** | Zero whitespace errors. |

## Test Defects Found & Fixed During Verification

Only test fixtures/harnesses were modified to align with existing application behavior (zero business-logic modifications were required):

1. `backend/tests/test_day7_acceptance.py`:
   - Fixed sale request payload field `extraDiscountInput` -> `extraDiscountAmount` (`SaleCreateRequest` schema field; `extraDiscountInput` is response-only).
   - Replaced post-commit SQL `UPDATE sales SET created_at=...` (which rightly triggered SQLite's immutability trigger) with `monkeypatch.setattr(sale_service, "utc_now", ...)` before each checkout. All original financial assertions passed unchanged.
2. `tests/day7_desktop_acceptance.py`:
   - `setup(ui)` now handles the active session created automatically by `/api/setup/complete` upon clicking `Open Store Workspace`.
   - `real_workflow(ui)` fills `#prod-stock` to `0` (`ProductFormDialog` defaults initial stock to `10`), reloads the workspace after its out-of-band `POST /api/purchases` API fixture so `AppContext` reflects received stock, uses CDP `Page.setDownloadBehavior` on Electron's isolated `persist:smartretail-desktop` partition, dispatches `rawKeyDown` + `char` + `keyUp` for `Enter` and `Page.bringToFront` for `F2`/`F9`, asserts the actual toast text `"Backup snapshot created"`, and checks persisted session/login on relaunch.

## Security & Bundle Hygiene Verification

- **Production dependency audits**: `npm --prefix frontend audit --omit=dev` returned `0` vulnerabilities; `npm --prefix desktop audit --omit=dev` returned `0` vulnerabilities; `pip-audit -r backend/requirements-pack.txt` reported `No known vulnerabilities found`. See [Security Review](SECURITY_REVIEW.md) for dev-dependency `electron-builder` transitive advisories.
- **Unpacked bundle hygiene**: Scanned `build\day7-rc1\win-unpacked\resources\` recursively and confirmed zero `.db`, `.sqlite`, `.env*`, `.log`, `.pem`, `.key`, `tests/`, or `backups/` files (only PyInstaller `.pyc` files under `_internal\alembic\`).
- **Orphaned lock handling**: `desktop/dist-installer/win-unpacked` could not be overwritten in-place because external orphaned processes (`PID 19244` and `PID 24024` from terminated parent PIDs `10228`/`10204`) held locks on `desktop/dist-installer/win-unpacked/resources/backend/smartretail-backend.exe`. Packaging used `-OutputDirectory build\day7-rc1` per `AGENTS.md`, leaving prior installers (`0.2.1`, `0.2.2`, `0.3.0`) intact.

## Windows Release Candidate Artifact

| Item | Value |
| --- | --- |
| Installer | `build\day7-rc1\SmartRetail-Setup-1.0.0-rc.1.exe` (local ignored build output) |
| Size | `148,514,330` bytes |
| SHA-256 | `8159e3b0ca8850a92c64870792a0e8b4dfdd2aae2a235fd6c93a0fb2e3b01d40` |
| Checksum sidecar | `build\day7-rc1\SmartRetail-Setup-1.0.0-rc.1.exe.sha256` (verified matching) |
| Authenticode | Unsigned |
| Application ID | `com.jantacreation.smartretail` |

## Pending Manual & Hardware Checks (Not Claimed Passed)

The following workstation checks require physical hardware or live shop-owner execution and remain **Pending** in [Day 7 Manual Acceptance](DAY7_MANUAL_ACCEPTANCE.md):

- [ ] Interactive NSIS installer (`SmartRetail-Setup-1.0.0-rc.1.exe`) fresh install and upgrade verification on the target shop Windows machine (preserving `%LOCALAPPDATA%\SmartRetail\app`).
- [ ] Physical USB keyboard-wedge barcode scanner end-to-end scan on the POS screen (`1366x768`) against printed labels.
- [ ] Physical thermal receipt (`58mm`/`80mm`) and `A4` printer output and alignment verification.
- [ ] Physical cash drawer variance check, external USB drive backup & native restore drill, and shopkeeper operator sign-off.

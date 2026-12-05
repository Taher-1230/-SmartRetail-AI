# SmartRetail Day 7 Verification Report

Verified on 5 December 2026 on branch `feature/day7-release` for Windows x64 release candidate **1.0.0-rc.2** (stabilized from `1.0.0-rc.1`). Verification used in-memory and file-backed SQLite databases, an isolated loopback PostgreSQL 17.12 instance, disposable AppData profiles, offline Chromium DNS blocking (`--host-resolver-rules="MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"`), and the packaged `build\day7-rc2\win-unpacked` desktop bundle.

## RC.2 Stabilization Fixes Verified

| ID | Summary of Fix / Investigation | Verification Evidence |
| --- | --- | --- |
| **BUG-001** | Added trusted `desktop:copyText` IPC handler (`desktop/src/ipc-handlers.ts`, `preload.ts`, `desktopBridge.ts`, `frontend/src/utils/clipboard.ts`) using Electron async `clipboard.writeText`/`readText`. Setup Wizard, Settings Security card, and Login recovery dialog now await the copy result, select text cleanly, and surface errors instead of faking success. | `desktop/tests/restore.test.ts` IPC check; `frontend/src/test/rc2-fixes.test.tsx` (2 tests); packaged Electron `window.smartretailDesktop.copyText` + `"Recovery code copied"` toast verified live in `build\day7-rc2`. |
| **BUG-002** | Added zero-category warning banner and `"Create Category"` CTA on `ProductsPage` navigating to `/settings?section=categories&returnTo=/products`, plus `"Return to Products"` banner in `SettingsPage`. | `frontend/src/test/rc2-fixes.test.tsx`; verified live in packaged `build\day7-rc2` (`Create a category before adding products` → category creation → return to `/products`). |
| **BUG-003** | Replaced hardcoded PostgreSQL copy on Overview, Settings, Product Import, Inventory, and Suppliers screens with `useDesktopEnvironment()` SQLite/Demo/PostgreSQL labels. | `frontend/src/test/rc2-fixes.test.tsx`; verified `"Local SQLite"` rendering live on Overview in packaged `build\day7-rc2`. |
| **BUG-004** | **Release blocker resolved**: Added numeric/decimal-string normalization (`requiredDecimal`/`optionalDecimal` in `desktop/src/printer-manager.ts`, `desktopDocumentPayload.ts`, `pdfInvoice.ts`) so Pydantic `Decimal` strings (`taxRate`, `advanceApplied`, `balanceDue`, `igstAmount`) never fail `PrintPayloadSchema`; added Return Credit Slip PDF export in `TransactionsPage`. | `desktop/tests/desktop.test.ts`; `frontend/src/test/rc2-fixes.test.tsx`; `tests/day7_print_smoke.cjs` via Electron 45.6.1 rendered 11 valid `%PDF` files including `decimal-invoice-{A4,58MM,80MM}`, `retail-bill-A4`, `legacy-demo-A4`, and labels (`40x25`, `50x25`, `A4`). |
| **BUG-005** | Rebuilt XLSX exporter (`backend/app/services/import_export_service.py`) with openpyxl styling (`#0F172A` bold white header, `freeze_panes = "A2"`, auto-filter, column widths, `"₹"#,##0.00` numeric currency cells, IST naive dates, formula injection guard `@` text cells), payment status & net-after-returns reconciliation columns on `Sales`, and a second `Returns & Refunds` worksheet. | `backend/tests/test_day7_rc2.py`; verified live `GET /api/import-export/export/sales?format=xlsx` download from packaged `build\day7-rc2` with `openpyxl` (`["Sales", "Returns & Refunds"]`, `freeze_panes == "A2"`, `InvoiceTotal == 6000.0`). |
| **BUG-007** | Fixed Overview Recharts `<Tooltip formatter>` key matching (`Revenue` vs `Gross Profit`) and renamed average KPI subtitles/cards to `Avg gross bill (excl. tax)` / `Avg Gross Bill (Excl. Tax)`. | `frontend/src/test/rc2-fixes.test.tsx`. |
| **ISSUE-006** | Audited `PointOfSalePage.tsx`, `posCalculations.ts`, `sale_service.py`, `pricing_service.py`, `order_service.py`, and `tax.py`: confirmed quantities `1–5` and repeated scans calculate `qty × unitPrice` accurately (`₹1,500`–`₹7,500`), while `₹24,000` (`4 × ₹6,000`) occurs only when an explicit `unitPriceOverride` of `6000` or custom price tier is supplied. Fixed stale `overrides`/`pricingOpen`/`priceReason` state not resetting on item removal or Clear Cart, clarified `Unit ₹ × Qty = Line ₹` labels, and added an inline warning when an override exceeds `2×` catalog price. | `backend/tests/test_day7_rc2.py`; `frontend/src/test/rc2-fixes.test.tsx`; verified live `4 × ₹1,500 = ₹6,000` checkout in packaged `build\day7-rc2`. |

## Automated Regression Summary (1.0.0-rc.2)

| Suite | Scope & Environment | Result | Notes |
| --- | --- | --- | --- |
| Backend SQLite suite | `pytest backend/tests` (Python 3.14.3, pytest 9.2.0) | **84 passed, 2 skipped** | The 2 skips are `test_postgresql_sqlite_parity.py`, executed live in the row below when `SMARTRETAIL_PARITY_PG_URL` is configured. |
| Live PostgreSQL 17.12 parity | `pytest backend/tests/test_postgresql_sqlite_parity.py` (`day5`, `day6-acceptance`) | **2 passed** | Ephemeral loopback PG 17.12 cluster (`smartretail_parity_<12hex>` owned by `smartretail_test`), dropped immediately after run. Exact paise/unit/COGS parity with SQLite (`86/86` combined backend coverage). |
| Frontend lint | `npm.cmd --prefix frontend run lint` (`oxlint src`, 100 files) | **Passed (0 warnings, 0 errors)** | Clean. |
| Frontend tests | `npm.cmd --prefix frontend test` (`vitest run`) | **27 passed** | `services.test.ts` (12) + `rc2-fixes.test.tsx` (6) + `app-e2e.test.tsx` (9). |
| Frontend build | `npm.cmd --prefix frontend run build` (`tsc -b && vite build`) | **Passed** | Produced `frontend/dist/`. Zero external CDN, Google Font, or runtime API URLs detected in `frontend/dist/index.html` or `assets/*.js`. |
| Desktop lint & build | `npm.cmd --prefix desktop run lint` & `run build` | **Passed** | `tsc -p tsconfig.json --noEmit` & emit clean for `1.0.0-rc.2`. |
| Desktop tests | `npm.cmd --prefix desktop test` (`vitest run`) | **19 passed** | `restore.test.ts` (8) + `desktop.test.ts` (11), including IPC clipboard auth check, Decimal-string invoice payload normalization, and software Code 128B SVG decoder (`JC-100001`, `D7-TEST-40X25`). |
| Print & PDF smoke | `tests/day7_print_smoke.cjs` via Electron 45.6.1 | **Passed (11 PDFs)** | Verified `invoice-{A4,58MM,80MM}`, `decimal-invoice-{A4,58MM,80MM}`, `retail-bill-A4`, `legacy-demo-A4`, and `labels-{40x25,50x25,A4}` inside Chromium `printToPDF`. |
| Packaged smoke & v0.2.2 upgrade | `tests/packaged_desktop_smoke.py --unpacked build\day7-rc2\win-unpacked` | **Passed** | Verified with extracted v0.2.2 backend: health proof, financial posting, authenticated restore, session revocation, actual v0.2.2 ledger upgrade, Real/Demo isolation, native & HTTP restore, SQLite `PRAGMA integrity_check`, graceful close (`2,606 ms`). |
| Packaged UI acceptance (`1366x768`) | `tests/day7_desktop_acceptance.py --unpacked build\day7-rc2\win-unpacked` | **Passed** | Covered setup wizard + `SR-` recovery code, categories, product + Code 128 barcode, supplier + purchase receipt, cash register open/close (`-₹50.00` variance), `F2`/keyboard barcode scan POS checkout, customers, expenses, financial report assertions + CSV/PDF export downloads, route overflow checks (`scrollWidth <= 1367`), manual backup snapshot, single-instance guard, Demo/employee `403` RBAC guards, restart persistence, and missing/corrupt ledger recovery screens. Graceful closes `984–1,210 ms`. |
| Offline DNS-blocked & RC.1 → RC.2 upgrade | `verify_rc2_packaged.py` against `build\day7-rc2\win-unpacked` | **Passed** | Launched `SmartRetail.exe` with `--host-resolver-rules="MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"` (external `fetch('https://example.com/')` blocked), verified `copyText` IPC, empty-category workflow, `4 × ₹1,500 = ₹6,000` sale, `openpyxl` validation of downloaded `Sales`/`Returns & Refunds` XLSX, Financial PDF export, restart persistence, and `1.0.0-rc.1` Real Store + Demo Mode ledger upgrade to `1.0.0-rc.2`. |
| Performance benchmarks (`1.0.0-rc.1` baseline) | `tests/day7_benchmark.py --unpacked build\day7-rc1\win-unpacked` | **Passed on RC.1 (`1k / 5k / 10k`)** | Recorded against `1.0.0-rc.1` before RC.2 bug fixes; not re-run after RC.2 code changes. See [Performance Report](PERFORMANCE_REPORT.md). |
| Diff & secret hygiene | `git diff --check`, `git ls-files` sensitive check | **Passed** | Zero whitespace errors; zero tracked `.env`, `.db`, `.sqlite*`, `.log`, `.pem`, `.key`, or `.exe` files. |

## Security & Bundle Hygiene Verification

- **Production dependency audits**: `npm --prefix frontend audit --omit=dev` returned `0` vulnerabilities; `npm --prefix desktop audit --omit=dev` returned `0` vulnerabilities; `pip-audit -r backend/requirements-pack.txt` reported `No known vulnerabilities found`. See [Security Review](SECURITY_REVIEW.md) for dev-dependency `electron-builder` transitive advisories.
- **Unpacked RC.2 bundle hygiene**: Scanned `build\day7-rc2\win-unpacked\resources\` recursively and confirmed `0` `.db`, `.sqlite*`, `.env*`, `.log`, `.pem`, `.key`, `tests/`, `backups/`, or `appdata/` files.
- **Preserved RC.1 & earlier artifacts**: Packaging RC.2 used `-OutputDirectory build\day7-rc2` cleanly without modifying `build\day7-rc1\SmartRetail-Setup-1.0.0-rc.1.exe` (`148,514,330` bytes, SHA-256 `8159e3b0ca8850a92c64870792a0e8b4dfdd2aae2a235fd6c93a0fb2e3b01d40`) or `desktop/dist-installer/` (`desktop/dist-installer/win-unpacked` remains held by pre-existing external processes `PID 19244`/`PID 24024`).

## Windows Release Candidate Artifact (1.0.0-rc.2)

| Item | Value |
| --- | --- |
| Installer | `build\day7-rc2\SmartRetail-Setup-1.0.0-rc.2.exe` (local ignored build output) |
| Size | `148,523,495` bytes |
| SHA-256 | `628425cbf8c54032dae4f9d4e579c7386637dde69041ef823bdf396d10c0ef65` |
| Checksum sidecar | `build\day7-rc2\SmartRetail-Setup-1.0.0-rc.2.exe.sha256` (verified matching) |
| Authenticode | Unsigned |
| Application ID | `com.jantacreation.smartretail` |

## Pending Manual & Hardware Checks (Not Claimed Passed)

The following workstation checks require physical hardware or live shop-owner execution and remain **Pending** in [Day 7 Manual Acceptance](DAY7_MANUAL_ACCEPTANCE.md):

- [ ] Interactive NSIS installer (`SmartRetail-Setup-1.0.0-rc.2.exe`) fresh install and in-place `1.0.0-rc.1` → `1.0.0-rc.2` upgrade verification on the target shop Windows laptop (preserving `%LOCALAPPDATA%\SmartRetail\app`).
- [ ] Physical USB keyboard-wedge barcode scanner end-to-end scan on the POS screen (`1366x768`) against printed `40×25 mm` and `50×25 mm` labels.
- [ ] Physical thermal receipt (`58mm`/`80mm`), `40×25 mm`/`50×25 mm` label, and `A4` printer output, quiet zones, and cutoff alignment verification.
- [ ] Physical cash drawer variance check, external USB drive backup & native restore drill, offline Wi-Fi/LAN disconnected boot drill, and shopkeeper operator sign-off.

# SmartRetail — Day 5 Verification & Test Report

**Branch:** `feature/day5-offline-desktop`  
**Build Version:** `0.2.1` (`Windows x64`, `desktop/dist-installer/SmartRetail-Setup-0.2.1.exe`)  
**Installer Size / SHA-256:** `118,278,114` bytes · `04a14d55ac0a8d15bef9662293867d90138c2583316f6a2e47041ac029f81ac3`  
**Report Policy:** Every passing result below was directly observed on the final Day 5 (`0.2.1`) codebase and packaged artifacts. Manual user installation/walkthrough of `SmartRetail-Setup-0.2.1.exe` and physical store hardware printing/scanning remain **Pending** prior to merging into `main`.

---

## 1. Automated Test & Static Analysis Results

| Check / Suite | Command | Result | Scope Verified |
| --- | --- | --- | --- |
| **Backend Pytest Suite** | `.\backend\.venv\Scripts\python.exe -m pytest backend\tests -c backend\pytest.ini -v` | **30 passed, 0 failed** | Days 1–4 API/RBAC/tax/WAC/returns + PostgreSQL schema isolation guard + Day 5 offline Setup/Restart/Scenario A/Backup/Restore + DPAPI/Recovery-Code rate-limit & session revocation + Demo isolation & corrupt/cross-env rejection + `0004 -> 0005` integer conversion (no double-scaling) + 10-thread SQLite `BEGIN IMMEDIATE` concurrency + sub-paise WAC & overflow guards. |
| **Isolated PG vs. SQLite Parity** | `.\backend\.venv\Scripts\python.exe ...\scratch\pg_vs_sqlite_parity.py` (`BypassSandbox: true`, temporary `tmp_*` PG schema) | **PASSED (`PG_VS_SQLITE_EXACT_PARITY_PASS=True`)** | Ran identical Day 5 purchase → sale → return scenario against isolated PostgreSQL schema (`dropped on exit`, `public` untouched) and local SQLite; verified exact paise-for-paise equality (`net_revenue=3000.00`, `gross_profit=1000.00`, `stock=18`, `cost_value=18000.00`). |
| **Frontend `oxlint` & TypeScript** | `npm --prefix frontend run lint` ; `.\frontend\node_modules\.bin\tsc.cmd -b frontend\tsconfig.json` | **0 warnings, 0 errors** (`77` files); **`tsc -b` exit 0** | Covers `SetupWizardScreen`, `RecoveryScreen`, `DesktopGate`, `SettingsBackupCard`, `SettingsSecurityCard`, `LoginPage` recovery/demo UI, `AppLayout` Demo Mode banner, and preserved web mode. |
| **Frontend Vitest Unit & E2E** | `npm --prefix frontend test` | **20 passed, 0 failed** (`services.test.ts` 12 + `app-e2e.test.tsx` 8) | Includes `0.2.1` regression tests for Demo Mode switch/reload + login + error-screen recovery, alongside Day 5 setup/backup/recovery and Day 3 POS/returns/RBAC suites. |
| **Desktop TypeScript & Vitest** | `npm --prefix desktop run lint` ; `npm --prefix desktop test` | **Exit 0**; **9 passed, 0 failed** | Covers dynamic CSP `connect-src` refresh across backend port changes, `desktop:reloadWindow` + `desktop:switchEnvironment` IPC allowlist, DPAPI fail-closed guards, AppData isolation, and print escaping. |

---

## 2. Compiled `0.2.1` Executable & Live Electron GUI Verification

Verified directly against `desktop/dist-installer/SmartRetail-Setup-0.2.1.exe`, `desktop/dist-installer/win-unpacked/resources/backend/smartretail-backend.exe` (`smoke_test_020.py`), and live Electron Chromium CDP execution serving `frontend/dist` (`e2e_packaged_electron_021.py`):

| Check | Result | Verified Evidence |
| --- | --- | --- |
| **Packaged Resource Hygiene** | **PASSED** | `win-unpacked/resources/` contains zero `.env*`, `.db`, `.sqlite*`, `.log`, `.dpapi`, or `tests/` files (`packaged_resource_hygiene_clean=true`), and installer SHA-256 matches `SmartRetail-Setup-0.2.1.exe.sha256`. |
| **Live Electron Demo Mode Switch & GUI Flow (`0.2.1` Fix)** | **PASSED** | Launched Electron (`SMARTRETAIL_SERVE_DIST=1`, `SMARTRETAIL_IGNORE_DOTENV=1`) in isolated temp AppData; clicked **Launch Isolated Demo Mode** -> verified `desktop:switchEnvironment` + `desktop:reloadWindow` updated CSP to the new Demo port, navigated to **Demo Login**, signed in as `demo-admin@smartretail.example`, created `"Packaged E2E Demo Duffle"`, completed POS sale (`stock: 10 -> 9`), closed and reopened verifying DPAPI session & Demo persistence, and clicked **Switch to Real Store** returning to **Offline Store Setup** Step 1 with zero production DB rows. |
| **Offline Initialization & 5-Step Setup API** | **PASSED** | Launched `smartretail-backend.exe` in a clean temp `SMARTRETAIL_DATA_DIR` with `DATABASE_URL` unset (`SMARTRETAIL_IGNORE_DOTENV=1`); auto-migrated SQLite `0001 -> 0005`, verified HMAC `/health` proof, `"database": "needs_setup"`, and `POST /api/setup/complete` (`201`) returning CSPRNG recovery code. |
| **Mandatory Business Scenario A (Offline EXE)** | **PASSED** | Travel Bag: purchased `20` @ `₹1,000`, sold `3` @ `₹1,500`, returned `1` resellable → dashboard net revenue `₹3,000.00`, gross profit `₹1,000.00`, remaining stock `18`, cost valuation `₹18,000.00`. |
| **Backup, Exclusive Restore & Relaunch** | **PASSED** | Created hot SQLite Online Backup (`POST /api/backups`), mutated live DB (`+1` sale), shut down backend (`POST /_internal/shutdown` exit `0`), ran `--verify-backup` & `--restore-file` exclusively, relaunched `.exe`, logged in offline, and confirmed restored figures (`3000.0`, `18`). |
| **Isolated Demo Mode (`smartretail_demo.db`)** | **PASSED** | Launched compiled `.exe` with `SMARTRETAIL_ACTIVE_ENV=demo`; verified separate `demo/data/smartretail_demo.db` creation and offline logins for both `demo-admin@smartretail.example` (`200`) and `demo-cashier@smartretail.example` (`200`). |
| **Graceful Shutdown & Process Cleanup** | **PASSED** | All 3 compiled `.exe` lifecycles exited `0` cleanly via `POST /_internal/shutdown` with zero orphaned processes. |

---

## 3. Security & Git Hygiene Audit

- **`git ls-files` Audit:** Zero tracked `.env`, `.db`, `.db-wal`, `.db-shm`, `.sqlite*`, `.dpapi`, `backups/`, `staging/`, `.exe`, or `*.log` artifacts.
- **Recovery Safety Guards Verified:**
  - Single-use recovery codes rate-limited (`5` failures / `15 min` → `429`), constant non-enumerating error shape (`401`), session invalidation (`token_version += 1`), and automatic code rotation.
  - Missing/corrupted initialized production SQLite DB transitions strictly to `recovery_required` instead of recreating an empty schema.
  - Cross-environment backup restores (`demo` ↔ `production`) and non-SQLite/corrupt files rejected in staging before modifying live data.
- **Primary Supabase `public` Schema:** Untouched throughout Day 5 (`0005` tested cleanly against isolated `tmp_*` schema only).

---

## 4. Pending Manual Verification Before `main` Merge

The following interactive checks on the rebuilt `0.2.1` desktop installer remain **Pending** user execution:
1. Run `desktop/dist-installer/SmartRetail-Setup-0.2.1.exe` (installing/upgrading on Windows) and confirm launch without internet/Supabase `.env`.
2. Verify clicking **Launch Isolated Demo Mode** (or **Switch to Real Store** if `active-env.json` is still on `demo`), signing into Demo Mode, then completing the 5-step **Offline Store Setup Wizard** and verifying offline POS billing, restart persistence, and backup/restore.
3. Physical thermal receipt (`80mm`/`58mm`), A4 invoice, Code 128 barcode label (`40×25 mm`/`50×25 mm`/`A4`), and USB HID scanner hardware calibration remain **Pending** shop hardware availability.

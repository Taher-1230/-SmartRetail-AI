# SmartRetail — Day 4 Verification & Test Report

**Branch:** `feature/day4-desktop`  
**Build Version:** `0.1.0` (`Windows x64`)  
**Report Policy:** Automated test suites, compiled executable smoke checks, runtime process/single-instance/shutdown audits, and confirmed manual NSIS installation & first-launch results reflect verified observations. Unexecuted workflows (offline billing, SQLite storage, authenticated desktop workflows, and physical hardware printing/scanning) are strictly marked **Pending** until executed and confirmed.

---

## 1. Confirmed Manual Installation & First-Launch Verification

Manually installed via `desktop/dist-installer/SmartRetail-Setup-0.1.0.exe` (`C:\Users\HP\Desktop\SmartRetail\SmartRetail.exe`) and confirmed by the user on Windows 11 x64:

| Item | Status | Confirmed Observation |
| --- | --- | --- |
| **NSIS Installer & Desktop Launch** | **PASSED (Manual)** | Installed and launched cleanly from desktop/installed binary (`SmartRetail.exe`). |
| **Native Window, Branding & Menu Bar** | **PASSED (Manual)** | Native Windows desktop frame, SmartRetail application icon/branding, and custom menu bar rendered properly. |
| **Offline React Startup & Gate UI** | **PASSED (Manual)** | React frontend loaded over local loopback server (`default-src 'self'`, `0` external CDN font dependencies) and displayed the expected **Database Setup Required** screen with zero bundled credentials. |
| **AppData Credential Isolation** | **PASSED (Verified)** | `%LOCALAPPDATA%\SmartRetail\app\config\` contains only `desktop-config.json` (`214` bytes); no `.env`, `runtime.env`, or development Supabase credentials were configured. |

---

## 2. Installed Desktop Runtime Lifecycle Verification

| Check | Method & Scope | Result |
| --- | --- | --- |
| **Single-Instance Lock** | Launched a second `C:\Users\HP\Desktop\SmartRetail\SmartRetail.exe` while the installed desktop instance was open (`PID 12488` backend active) | **PASSED:** Second instance exited immediately (`EXIT_CODE=0`) without spawning an additional window or extra `smartretail-backend.exe` process (`AFTER_SINGLE_INSTANCE_BACKEND_PIDS=12488`). |
| **Graceful Backend Shutdown & Zero Orphaned Processes** | Audited `%LOCALAPPDATA%\SmartRetail\app\logs\desktop-backend.log` across 5 consecutive installed desktop restarts + active `Get-Process` inspection (`smartretail-backend`) | **PASSED:** Every closed session logged `Shutting down -> Waiting for application shutdown. -> Application shutdown complete. -> Finished server process` (`~0.11s` per exit across PIDs `15536`, `15372`, `17640`, `17864`, `4024`); only the active open window's single backend (`PID 12488`) runs while open. |
| **Isolated Compiled `.exe` Lifecycle Smoke Test** | Executed `backend/dist/smartretail-backend/smartretail-backend.exe` in a temporary AppData dir (`SMARTRETAIL_IGNORE_DOTENV=1`, empty `DATABASE_URL`) via `smoke_test_backend_exe.py` | **PASSED (`COMPILED_EXE_SMOKE_PASS=True`, `PORT=54947`, `EXIT_CODE=0`):** Verified HMAC-SHA256 `/health` proof, `"database": "unconfigured"`, `403` without launch token, `503 DATABASE_UNCONFIGURED` with token, `OPTIONS` preflight `200`, secret-redacted `logs/backend.log`, and clean `POST /_internal/shutdown` exit. |

---

## 3. Automated Regression Verification Summary

| Check / Suite | Command | Result | Scope / Notes |
| --- | --- | --- | --- |
| **Backend Pytest** | `.\backend\.venv\Scripts\python.exe -m pytest backend\tests -c backend\pytest.ini -v` | **24 passed, 0 failed** | Covers existing Days 1–3 API, PostgreSQL isolation guard, password reset CLI, P0/P1 tax/WAC/returns, plus 6 Day 4 desktop security, AppData, HMAC `/health`, `503` degraded DB, log redaction, and `GET /api/insights` tests. |
| **Frontend `oxlint` & TypeScript** | `npm --prefix frontend run lint ; .\frontend\node_modules\.bin\tsc.cmd -b frontend\tsconfig.json` | **0 warnings, 0 errors** (`70` files); **`tsc -b` exit 0** | Preserves existing web mode (`npm run dev` / browser runtime) alongside Electron `DesktopGate`, `BusinessInsightsPage`, and native print integration. |
| **Frontend Vitest Unit + E2E** | `npm --prefix frontend test` | **15 passed, 0 failed** (`services.test.ts` 11 + `app-e2e.test.tsx` 4) | Covers desktop/insights service behavior, RBAC UI masking, POS checkout, suppliers/purchases, and sales returns against mocked HTTP. |
| **Desktop Electron TypeScript** | `npm --prefix desktop run lint` | **Passed (exit 0)** | Strict TypeScript verification across Electron Main, Preload, Static Server, Backend Manager, IPC Handlers, and Printer Manager. |
| **Desktop Vitest Unit & Security Suite** | `npm --prefix desktop test` | **8 passed, 0 failed** (`desktop/tests/desktop.test.ts`) | Verifies offline CSP (`default-src 'self'`), path traversal defenses, IPC sender checks, display bounds clamping, AppData isolation, and isolated print HTML escaping / Code 128 SVG output. |

---

## 4. Packaging, Security & Git Hygiene Audit

- **NSIS Windows x64 Preview Installer:** `desktop/dist-installer/SmartRetail-Setup-0.1.0.exe` (**`118,156,934` bytes**)  
  **SHA-256 (`SmartRetail-Setup-0.1.0.exe.sha256`):** `9768c21fbf20c4c82c67606342cbcc1860e692de355362cd992064f71ebae817`
- **Secret & CDN Scan:** Audited all `54` modified and untracked source/config/doc files for database URLs, JWT secrets, Supabase keys, and `fonts.googleapis.com` / `fonts.gstatic.com` — **0 matches** (`VERIFIED_ZERO_GOOGLE_FONTS_CDN` across source and `frontend/dist`).
- **Bundle & Git Exclusions:** Verified `.env*`, `desktop/dist-installer/`, `desktop/dist/`, `desktop/node_modules/`, `backend/dist/`, `backend/build/`, `backend/.venv/`, `backend/.venv-pack/`, private databases, and logs are excluded via `.gitignore` (`0` tracked via `git ls-files`).
- **Supabase Integrity:** Zero live Supabase PostgreSQL records were modified during Day 4 implementation or verification.

---

## 5. Pending Items (Deferred to Day 5 / Future Acceptance)

- **Offline Billing & Local SQLite Storage — PENDING (Scheduled Day 5):** Full SQLite runtime integration (`BEGIN IMMEDIATE`, WAL crash recovery, integer-paise financial precision, batch Alembic migrations) is planned in [OFFLINE_MIGRATION_PLAN.md](./OFFLINE_MIGRATION_PLAN.md) and intentionally not implemented yet.
- **Authenticated Desktop Workflows — PENDING:** Interactive desktop verification of login, POS checkout, Business Insights, Purchases, Sales Returns, Settings, and native Save PDF inside the packaged app remains **Pending** until Day 5's embedded SQLite engine (or an explicit isolated desktop database) is connected.
- **Physical Printer & USB Barcode Scanner Hardware — PENDING:** Native Windows print dialogs (`A4`/`80mm`/`58mm` and `40×25mm`/`50×25mm`) and USB HID scanner calibration on physical counter devices have not been executed yet.
- **Code Signing Certificate:** `SmartRetail-Setup-0.1.0.exe` is an unsigned preview build; Authenticode signing remains required before broad distribution without SmartScreen prompts.

# SmartRetail — Windows Desktop Build & Packaging Guide

## 1. Prerequisites

- **Windows 10 / 11 (x64)**
- **Python 3.14.3** (dev `.venv` + isolated packaging `.venv-pack`)
- **Node.js 24.14.0 and npm 11.9.0** were used for the Day 5 review.
- **PowerShell 5.1+**

---

## 2. Isolated Python Packaging Environment (`backend/.venv-pack`)

PyInstaller (`6.22.3`) and `pyinstaller-hooks-contrib` (`2026.10`) live in a separate virtual environment (`backend/.venv-pack`) via `backend/requirements-pack.txt` so runtime dependencies in `backend/.venv` stay clean:

```powershell
cd backend
python -m venv .venv-pack
.\.venv-pack\Scripts\python.exe -m pip install -r requirements-pack.txt
```

To regenerate desktop app icons (`desktop/assets/icon.ico` and `desktop/assets/icon.png`), run from repo root:
```powershell
.\backend\.venv-pack\Scripts\python.exe scripts\generate-icon.py
```

---

## 3. Running Desktop Development Mode

`scripts/dev-desktop.ps1` launches Vite (`http://127.0.0.1:5173`), compiles `desktop/dist`, starts Electron pointing at `backend/.venv`, and cleans up Vite on exit:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\dev-desktop.ps1
```

In development mode:
- Data/logs/preferences write to `%LOCALAPPDATA%\SmartRetail\dev\`.
- Unpackaged Real Store may load `backend/.env`. For offline development against a disposable ledger, use the scoped environment specified in [AGENTS.md](../AGENTS.md).

---

## 4. Reproducible Production Build (`SmartRetail-Setup-0.3.0.exe`)

### Step A — Freeze FastAPI Backend Only (Optional Standalone Check)
```powershell
powershell -ExecutionPolicy Bypass -File scripts\build-backend.ps1
```
Uses `backend/smartretail-backend.spec` (`--onedir`) to build `backend/dist/smartretail-backend/smartretail-backend.exe` and automatically fails the build if `.env*`, `*.sqlite*`, or `tests/` appear inside the bundle.

### Step B — Full End-to-End Windows NSIS Installer Build
```powershell
powershell -ExecutionPolicy Bypass -File scripts\build-desktop.ps1
```
Executes four clean stages:
1. Builds `frontend/dist` (`npm --prefix frontend run build`) with offline fonts and zero external Google Fonts CDNs.
2. Freezes `backend/dist/smartretail-backend/smartretail-backend.exe` via `scripts/build-backend.ps1`.
3. Compiles Electron TypeScript (`npm --prefix desktop run build`).
4. Packages the NSIS x64 installer (`desktop/electron-builder.yml`) reading the version dynamically from `desktop/package.json` (`0.3.0`) and outputs:
   - `desktop/dist-installer/SmartRetail-Setup-0.3.0.exe`
   - `desktop/dist-installer/SmartRetail-Setup-0.3.0.exe.sha256`

To verify installer integrity:
```powershell
Get-Content desktop\dist-installer\SmartRetail-Setup-0.3.0.exe.sha256
Get-FileHash -Algorithm SHA256 desktop\dist-installer\SmartRetail-Setup-0.3.0.exe
```

---

## 5. Packaged Configuration & Security Notes

- **Zero Bundled Credentials & Automatic Offline SQLite:** Neither `.env` nor database URLs/keys are packaged inside the installer. When no `database.json` override is present, SmartRetail automatically initializes offline SQLite (`%LOCALAPPDATA%\SmartRetail\app\data\smartretail.db`) via Alembic `0001`–`0011` and opens the 5-step **Offline Store Setup Wizard**.
- **Windows DPAPI Session Signing:** Per-environment JWT signing secrets (`jwt-secret-production.dpapi`, `jwt-secret-demo.dpapi`) are encrypted via Electron `safeStorage` (Windows DPAPI) inside `%LOCALAPPDATA%\SmartRetail\app\config\`; packaged mode requires DPAPI availability.
- **Optional PostgreSQL Override (`database.json`):** Advanced setups targeting an external PostgreSQL server can place `{"databaseUrl": "postgresql+psycopg://..."}` inside `%LOCALAPPDATA%\SmartRetail\app\config\database.json`. This applies to Real Store. Demo Mode uses its own managed SQLite database.
- **Earlier releases:** Versioned installers already in the output directory are retained when building a new version.
- **Installer Behavior:** NSIS per-user installation (`perMachine: false`), Desktop & Start Menu shortcuts, and `deleteAppDataOnUninstall: false` so shop data, printer preferences, backups, and logs survive `0.2.2 → 0.3.0` upgrades and uninstalls.
- **Unsigned Installer Caveat:** `SmartRetail-Setup-0.3.0.exe` is unsigned. Windows SmartScreen may prompt during installation.

## Packaged tests on disposable ledgers

Run the smoke runner from the repository root with the packaged directory and a preserved 0.2.1 backend and its supporting files. The runner creates its own temporary application data and Chromium profile.

```powershell
& '.\backend\.venv\Scripts\python.exe' -B tests\packaged_desktop_smoke.py --unpacked 'desktop/dist-installer/win-unpacked' --previous-backend '<preserved 0.2.1 backend directory>\smartretail-backend.exe'
```

See the [Day 5 verification report](DAY5_TEST_REPORT.md).

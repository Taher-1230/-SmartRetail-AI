# SmartRetail — Desktop Architecture (Day 4)

## 1. High-Level Process Architecture

SmartRetail runs as a **three-process isolated Windows desktop architecture** communicating strictly over loopback (`127.0.0.1`) and a tiny allowlisted Electron IPC surface:

```text
+-------------------------------------------------------------------+
| Electron Main Process (Node.js)                                   |
|  - Single-instance lock, window bounds & native menu              |
|  - Generates CSPRNG SMARTRETAIL_DESKTOP_TOKEN (per launch)        |
|  - Loopback Static Server: http://127.0.0.1:<uiPort> (frontend)   |
|  - BackendManager: spawns smartretail-backend.exe on <apiPort>    |
|  - webRequest hook: injects X-SmartRetail-Desktop-Token ONLY for  |
|    mainWindow.webContents.id -> exact apiOrigin                   |
|  - Hidden offscreen BrowserWindow for isolated receipt/label PDF  |
+------------------------------+------------------------------------+
                               |
         IPC (6 allowlisted channels, Zod-validated, origin-checked)
                               |
+------------------------------v------------------------------------+
| Electron Preload & Sandbox Renderer (Chromium)                    |
|  - Origin: http://127.0.0.1:<uiPort> (strict offline CSP 'self')  |
|  - contextIsolation=true, sandbox=true, nodeIntegration=false     |
|  - Never sees SMARTRETAIL_DESKTOP_TOKEN or DB URL                 |
|  - Standard fetch(..., { credentials: 'include' }) -> apiOrigin   |
|  - Receives HttpOnly SameSite=Lax JWT cookie + CSRF Origin check  |
+------------------------------+------------------------------------+
                               |
         Loopback HTTP (X-SmartRetail-Desktop-Token + Cookie)
                               |
+------------------------------v------------------------------------+
| FastAPI + Uvicorn Child Process (PyInstaller --onedir / Python)   |
|  - Listens strictly on 127.0.0.1:<apiPort>                        |
|  - Outermost CORSMiddleware -> OPTIONS preflight succeeds         |
|  - desktop_token_middleware (constant-time hmac.compare_digest)   |
|  - /health?nonce=<hex> -> HMAC-SHA256 X-SmartRetail-Desktop-Proof |
|  - Existing user JWT + RBAC + CSRF Origin enforcement preserved   |
+-------------------------------------------------------------------+
```

---

## 2. Origin Alignment, Cookies & CSRF

Why the packaged React UI is served from `http://127.0.0.1:<uiPort>` (`desktop/src/static-server.ts`) instead of `file://`:
1. **`SameSite=Lax` HttpOnly Cookies:** FastAPI issues auth tokens in `smartretail_access_token` cookies (`HttpOnly`, `SameSite=Lax`). Because `http://127.0.0.1:<uiPort>` and `http://127.0.0.1:<apiPort>` are **same-site** (`127.0.0.1`), Chromium attaches cookies across port differences reliably while rejecting third-party origins. `file://` URLs suffer null-origin / cookie jar inconsistencies.
2. **CSRF Origin Integrity:** `backend/app/main.py` enforces trusted `Origin` / `Referer` checks on cookie-authenticated mutations. Electron launches FastAPI with `CORS_ORIGINS=<uiOrigin>` and serves `frontend/dist` from `uiOrigin`, keeping CSRF protection active rather than disabling it.
3. **Offline Security Headers:** `static-server.ts` prevents directory traversal (`resolveSafeStaticAssetPath`), sets `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and injects:
   ```text
   default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline';
   img-src 'self' data: blob:; font-src 'self' data:;
   connect-src 'self' http://127.0.0.1:<apiPort>; object-src 'none';
   frame-ancestors 'none'; base-uri 'self'
   ```

---

## 3. Loopback Authentication & Threat Mitigations

Every local desktop launch enforces defense-in-depth between Main, Renderer, and FastAPI:

| Threat | Mitigation Implemented |
| --- | --- |
| **Untrusted local script calling localhost FastAPI** | `desktop_token_middleware` requires `X-SmartRetail-Desktop-Token` matching per-launch CSPRNG `SMARTRETAIL_DESKTOP_TOKEN` via `hmac.compare_digest`. Fail-closed (`503` if token env missing/short, `403` if header missing/invalid). |
| **Renderer XSS / DevTools leaking launch secret** | Renderer & `preload.ts` **never receive** `SMARTRETAIL_DESKTOP_TOKEN` or `DATABASE_URL`. Only Main Process `desktopSession.webRequest.onBeforeSendHeaders` injects `X-SmartRetail-Desktop-Token`, strictly checking `reqOrigin === apiOrigin && details.webContentsId === mainWindow.webContents.id`, and actively strips the header on any other target. |
| **Broken CORS Preflight** | `CORSMiddleware` is mounted outermost so browser `OPTIONS` preflights succeed (`200`) without weakening `GET`/`POST`/`PUT`/`DELETE` token checks. |
| **Rogue process listening on `apiPort`** | `BackendManager` calls `GET /health?nonce=<32-hex>` and verifies `X-SmartRetail-Desktop-Proof == HMAC-SHA256(SMARTRETAIL_DESKTOP_TOKEN, "smartretail-desktop-health:" + nonce)` before marking the backend ready. |
| **Unauthorized local shutdown** | `POST /_internal/shutdown` executes only in desktop mode when protected by `desktop_token_middleware` (and only reachable after Main Process authenticates). |
| **Token forwarding via `3xx` redirects** | `desktopSession.webRequest.onHeadersReceived` cancels any `300–399` response from `apiOrigin`. |
| **Cross-app Chromium cookie leakage** | Window uses isolated partition `persist:smartretail-desktop`. External navigations and popups are blocked by `setWindowOpenHandler(() => ({ action: 'deny' }))` and `will-navigate` origin checks. |
| **IPC Abuse** | `assertTrustedIpcSender` verifies `event.senderFrame.url` matches `expectedUiOrigin`; all payloads are validated with `zod`; print IPC builds sanitized HTML inside Main Process using typed schemas rather than accepting raw HTML from Renderer. |
| **Sensitive secrets in logs / CLI** | `backend/desktop_entry.py` forbids non-loopback `--host`, passes secrets strictly via `env`, installs `RedactingLogFilter` on rotating log files, and `BackendManager` redacts DB URLs, Bearer tokens, cookies, and desktop tokens in memory logs. |

---

## 4. Environment-Separated AppData Layout

Both Electron (`desktop/src/app-paths.ts`) and Python (`backend/app/utils/app_paths.py`) resolve writable folders under `%LOCALAPPDATA%\SmartRetail\<bucket>\` without ever writing inside `Program Files` or unpacked PyInstaller folders:

- `dev` (`%LOCALAPPDATA%\SmartRetail\dev\`): Local developer desktop runs (`scripts/dev-desktop.ps1`)
- `test` (`%LOCALAPPDATA%\SmartRetail\test\`): Automated Vitest / Pytest desktop tests
- `app` (`%LOCALAPPDATA%\SmartRetail\app\`): Packaged production Windows install (`app.isPackaged === true` and `APP_ENV=production`)

Subdirectories inside each bucket:
- `data/` — future Day 5 local SQLite database files
- `config/` — `desktop-config.json` (printer preferences, window bounds) and optional packaged `runtime.env` (`DATABASE_URL` / persistent `JWT_SECRET_KEY`)
- `logs/` — `backend.log` rotating logs (`2 MB x 3 backups`, regex-redacted)
- `backups/` — local backup storage (preserved across uninstall: `deleteAppDataOnUninstall: false`)
- `exports/` — default save directory for PDF / data exports
- `media/` — local assets / store logos
- `ml/` — reserved for future local analytics artifacts

When `sys.frozen` is true (packaged `.exe`) or `SMARTRETAIL_IGNORE_DOTENV=1` is set, `backend/app/config.py` **ignores repository `.env` files**, requiring runtime config from Main Process environment / user AppData config. If `DATABASE_URL` is absent, `/health` still boots cleanly with `"database": "unconfigured"` (`503 DATABASE_UNCONFIGURED` on API queries) so React renders the honest **Database Setup Required** screen.

---

## 5. Isolated Native Printing Flow (`desktop/src/printer-manager.ts`)

1. User clicks **Print** or **Save PDF** inside `InvoicePrintModal` or `BarcodePrintModal`.
2. Renderer sends a **typed structured payload** (`invoice` with shop/tax/item/total fields, or `barcode_labels` with SKU/name/price/barcode/size) through `window.smartretailDesktop.printDocument` / `saveDocumentPdf`.
3. `printer-manager.ts` validates the payload with `zod`, escapes all HTML text nodes, renders deterministic **Code 128B SVG** bars in Node (`desktop/src/code128.ts`) when printing barcode labels, builds an isolated document HTML string in Main Process (`sandbox: true` hidden offscreen `BrowserWindow`), waits `did-finish-load`, and either prints to the selected printer (respecting `silentPrintEnabled` which defaults to `false`) or exports to PDF via native `dialog.showSaveDialog` + `webContents.printToPDF(...)`.
4. The hidden print window is destroyed in a `finally` block so background memory never leaks.

## Day 5 stabilization in 0.2.2

The Windows package uses Electron 45. Main routes restore operations through a trusted, launch-token-protected backend endpoint. The main window and top frame are checked before privileged restore IPC. The renderer receives neither the desktop launch token nor the single-use restore permit. Main reads the HTTP-only session cookie from its dedicated Chromium partition and invokes a maintenance backend only after graceful server exit.

Initialized stores require a current administrator. Missing or corrupt ledgers use separately rate-limited backup administrator authentication. The CLI consumes a permit bound to the active launch, workspace, path, and verified bytes under the OS ledger lock. Lifecycle operations serialize restore with environment switching and backend restart. A new ledger session epoch invalidates JWTs across both HTTP and native restores.

See the [current restore workflow](BACKUP_RESTORE_GUIDE.md) and [verification report](DAY5_TEST_REPORT.md).

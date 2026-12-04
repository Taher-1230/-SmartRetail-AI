# SmartRetail Day 5 stabilization verification

- **Review date** 2026-12-04
- **Feature branch** `feature/day5-offline-desktop`
- **Baseline reviewed commit** `76b15549acb589b7fabc1b765a77ff6f6460086e`
- **Release under test** SmartRetail `0.2.2` on Windows x64

## Root causes and fixes

| Root cause | Fix and evidence |
| --- | --- |
| The HTTP restore's database dependency stayed registered during its own maintenance drain. Closing the SQLAlchemy session did not close the request tracking scope. | Authenticate and revalidate the administrator inside the tracked scope, release the session, then claim exclusive maintenance. The authenticated file-backed request returned HTTP 200, retained newer records in the safety snapshot, reopened the restored ledger, and revoked the pre-restore session. Separate tests held an active write, rejected new work and another restore, and confirmed the gate clears on drain timeout. |
| Native restore trusted renderer origin and confirmation without checking the operator. The maintenance CLI lacked the active database instance ID. | Main checks the calling top frame and obtains the HTTP-only cookie from the dedicated Chromium partition. The backend issues a one-use authorization. The CLI rechecks the live administrator under the OS ledger lock and validates source path, checksum, workspace, schema, and identity. Tests cover anonymous, employee, expired, revoked, wrong-launch and cross-environment requests, replay, and confirmation. Missing or corrupted ledgers use rate-limited backup administrator authentication. A new workspace import requires explicit confirmation. |
| An interrupted swap could pair old WAL or SHM files with a replacement database during startup. | SQLite checkpoints and leaves WAL mode before the atomic swap. The restore service verifies the staged database and pre-restore snapshot, records durable progress, and confirms the installed SQLite integrity, foreign keys, schema, and identity. Seven fault-injection tests restarted the application after successive durable boundaries. Active or unexplained sidecars are preserved. |
| An older backup can contain the same account or earlier session versions. | A new persistent workspace session epoch revokes older JWTs across HTTP restore and the native backend restart. |

[Restore state machine](BACKUP_RESTORE_GUIDE.md) · [Authenticated restore tests](../backend/tests/test_restore_stabilization.py) · [Native IPC tests](../desktop/tests/restore.test.ts)

## Test results

| Suite | Observed result |
| --- | --- |
| Backend Pytest with live PostgreSQL | **60 passed**, including 28 restore stabilization tests and one exact financial parity test. There were 78 deprecation warnings from Starlette, Alembic, and SQLite's datetime adapter. |
| Frontend Vitest | **20 passed** across two suites. Oxlint, TypeScript, and the production build passed. Vite warned about the 1.71 MB minified chunk. |
| Desktop Vitest | **16 passed** across two suites, including seven native authorization and lifecycle tests. TypeScript lint and compilation passed. Vite flagged future native loading of the existing CommonJS test config. |

PostgreSQL 17.12 and SQLite 3.50.4 both reached Alembic revision `0005`. Purchasing 20 travel bags at ₹1,000, selling three at ₹1,500, and accepting one resellable return produced ₹3,000.00 net revenue, ₹1,000.00 gross profit, 18 units remaining, and ₹18,000.00 inventory cost on both engines. The test compared exact Decimal totals, checked SQLite integer and PostgreSQL numeric storage, and verified the disposable PostgreSQL `public` schema held no application tables. The temporary loopback server was stopped. Supabase and business data were outside the test scope. [Live parity test](../backend/tests/test_postgresql_sqlite_parity.py)

## Dependency security

| Package | Before | 0.2.2 | Scope |
| --- | --- | --- | --- |
| Electron | 35.7.5 | 45.6.1 | Shipped runtime |
| Zod | 3.25.76 | 4.6.7 | Shipped IPC validation |
| Electron Builder | 26.18.0 | 26.18.0 | Build tooling |
| Vitest | 3.2.7 | 5.1.2 | Test tooling |

Host Node 24.14.0 and npm 11.9.0 were used. Electron 45 omits default-printer and status fields from printer discovery. The bridge preserves the fields when the API reports them. The OS still provides the default printer at print time.

- Reviewed Electron advisories included context isolation for apps exposing Promise-returning preload functions to untrusted content (`<39.8.9` on the old line), offscreen rendering when child windows are permitted (`<39.8.1`), asynchronous handlers for fullscreen and pointer or keyboard lock requests (`<38.8.6`), and the certificate mitigation for interceptable TLS connections (`<42.11.16`). SmartRetail loads local content, denies child windows, and handles permission denial synchronously. Electron 45.6.1 falls outside the audited affected ranges. [Context isolation](https://github.com/advisories/GHSA-h7rp-cf8h-j98x) · [Offscreen windows](https://github.com/advisories/GHSA-532v-xpq5-8h95) · [Permission callbacks](https://github.com/advisories/GHSA-8337-3p73-46f4) · [TLS certificate mitigation](https://github.com/advisories/GHSA-jr5w-w6x2-84p9)
- Zod `<4.6.6` can exhaust memory when validating oversized constrained collections. The release uses Zod 4.6.7 and the native IPC suite passed. [Zod advisory](https://github.com/advisories/GHSA-mrhx-c7xc-m3w5)
- The frontend and desktop production dependency audits each returned zero findings. The full desktop audit returned one high and six moderate entries. The remaining high severity entry was `tar@7.5.24` in packaging tooling, including archive handling advisories with fixes through `8.0.2`. The moderate entries came from `minimatch` and its consumers in the Electron Builder dependency chain. Builds use the checked-in lockfile and official release archives. [Windows archive handling](https://github.com/advisories/GHSA-mpg7-vg3p-wc3f) · [Minimatch advisory](https://github.com/advisories/GHSA-g3hv-75wg-m249) · [Minimatch advisory](https://github.com/advisories/GHSA-c859-jr93-m5j4)

## Installer and packaged checks

- **Installer** `desktop/dist-installer/SmartRetail-Setup-0.2.2.exe`, 149,634,656 bytes, Windows x64. SHA-256 `1a28f20ba39ae6d10868ca7608464c4daa8941747a847dab8953da8937a2f5cb` matches the checksum sidecar. Authenticode reported `NotSigned`.
- Fresh Vite, PyInstaller 6.22.3, Electron TypeScript, and NSIS stages passed. The NSIS application ID remains `com.jantacreation.smartretail` and uninstall preserves AppData. We extracted the actual installer and confirmed that its SmartRetail executable, app.asar, and compiled backend matched the build output byte for byte.
- The compiled backend passed HMAC health proof, fresh setup, authenticated HTTP restore, session revocation, relogin, and graceful shutdown. The packaged Electron GUI signed into ledgers created by the compiled 0.2.1 backend, confirmed Real Store and Demo records were preserved and separate, rejected anonymous and employee restores, and completed an administrator restore with relogin and SQLite integrity checks.
- The first packaged run exceeded the graceful-shutdown deadline and exited the restore flow before launching maintenance. The extracted-payload rerun and three more fresh-workspace runs passed. The initial delay did not recur. The injected shutdown-timeout test verifies that a timeout prevents the restore executable from running.
- The unpacked resources and app.asar passed the sensitive filename check. app.asar contained Zod 4.6.7 as the sole packaged desktop Node dependency. Electron Builder, tar, minimatch, and Vitest were absent from the runtime payload. The actual app reported Electron 45.6.1.
- The tested upgrade opened both durable 0.2.1 ledgers through the packaged 0.2.2 runtime on a disposable root. Windows installer registration and in-place upgrade on an installed workstation are deferred to Day 7. [Package smoke runner](../tests/packaged_desktop_smoke.py)

The required source, isolation, shipped-dependency, and runtime checks cleared the Day 5 merge gate.

## Manual acceptance

The user previously confirmed installation, demo login, environment switching, product creation, barcode generation, and purchase management in Windows build `0.2.1`.

Day 7 retains Windows installer registration and upgrade, real-store onboarding, full offline billing and returns, restart persistence, hardware printing and barcode alignment, USB scanner testing, and backup recovery drills.

# SmartRetail Day 6 verification report

Verified on 5 December 2026 in the `feature/day6-business-management` checkout. The Windows x64 release candidate is **0.3.0**. Tests used disposable SQLite files, an isolated PostgreSQL 17 loopback server, and temporary desktop profiles.

## Regression results

| Area | Observed result |
| --- | --- |
| Backend | **82 passed** with Python 3.14.3 and pytest 9.2.0. Included live PostgreSQL parity, file-backed SQLite, migration, journal, concurrency, recovery and authorization coverage. |
| Frontend | **21 passed**. Lint and the production build passed. |
| Desktop | **16 passed**. TypeScript lint and build passed. |
| Package | PyInstaller and NSIS x64 build passed. The extracted Electron and backend executables passed the packaged smoke test. |

Backend warnings are deprecations from Starlette's HTTP test client, Alembic's legacy configuration separator, and SQLite's Python datetime adapter. Vite reported the large frontend chunk and the future desktop config-loader warning. The test fixture cleanup was adjusted for pytest 9's handling of Starlette application state.

## Financial acceptance

The GST-disabled scenario ran through the HTTP API on both database engines. It opened a register with INR 5,000, received 20 bags at INR 1,000, paid INR 8,000 by bank transfer, sold three bags at INR 1,500, received INR 2,500 cash, collected another INR 1,000 cash, recorded INR 300 cash operating expense, and paid INR 2,000 cash toward the supplier balance.

| Measure | File-backed SQLite | Isolated PostgreSQL |
| --- | ---: | ---: |
| Sales revenue | INR 4,500.00 | INR 4,500.00 |
| Cost of goods sold | INR 3,000.00 | INR 3,000.00 |
| Gross profit | INR 1,500.00 | INR 1,500.00 |
| Operating expenses | INR 300.00 | INR 300.00 |
| Estimated operating profit | INR 1,200.00 | INR 1,200.00 |
| Customer receivables | INR 1,000.00 | INR 1,000.00 |
| Supplier payables | INR 10,000.00 | INR 10,000.00 |
| Remaining units | 17 | 17 |
| Inventory valuation | INR 17,000.00 | INR 17,000.00 |
| Expected physical cash | INR 6,200.00 | INR 6,200.00 |

Journal debits and credits matched. Collections and supplier settlements left one sale and one purchase. Cash receipts totaled INR 3,500 and cash outflows totaled INR 2,300. The INR 8,000 bank payment appeared separately. Closing at a counted INR 6,150 produced a variance of INR −50.

Targeted tests covered credit approval, competing collections and supplier payments, split-tender rollback, refund retries, immutability, expense reversal, register corrections, wholesale tiers, MRP, competing reservations, cancellation, and one-time advance application. The four-decimal costing test posted INR 2,000.01 as line COGS and reversed it across two returns of INR 1,000.00 and INR 1,000.01.

## Upgrade, recovery and security

- The compiled backend extracted from the checksum-verified v0.2.2 installer created disposable Real Store and Demo ledgers. The v0.3.0 package opened both at the current schema and restored compatible v0.2.2 snapshots through native and HTTP workflows. A historical INR 3,000 invoice and eight remaining stock units were preserved. The purchase remained visibly unreconciled and the migrated backup contained zero fabricated payment rows.
- The current package passed backend health proof, financial posting, authenticated restore, session revocation and relogin. The packaged Electron test covered environment switching, denial for an unauthenticated session and an employee, and administrator native restore. SQLite integrity checks passed.
- File-backed tests restored the current financial, register, reconciliation and order records. They also exercised write exclusion, expired or revoked authorization, invalid backups, the simulated interruption stages and the staged migration failure path. Live PostgreSQL tests verified row-level security on the new tables.
- The Git path scan found zero tracked or reachable-history installer, database, backup, key or private environment files. Credential-pattern matches were confined to the tracked example template and synthetic test fixtures. The extracted resources and application archive passed their private-artifact and test-source scans.
- Frontend and desktop production npm audits returned zero findings. The full frontend audit also returned zero. The Python package audit found a test-only pytest advisory and returned zero findings across 54 packages after the upgrade. The full desktop audit still reports one high `tar` finding and six moderate findings in the Electron Builder and minimatch toolchain. The audited installer archive excludes those dependencies.

## Windows artifact

| Item | Value |
| --- | --- |
| Installer | `desktop/dist-installer/SmartRetail-Setup-0.3.0.exe` |
| Size | 149,329,399 bytes |
| SHA-256 | `fb1261163d14695701b82b92f8127434cf28f3b6bd0b3a3f9ddaa4f8030c1d94` |
| Authenticode | Unsigned |
| Application ID | `com.jantacreation.smartretail` |
| AppData | Existing workspace paths retained. NSIS preserves AppData on uninstall. |

The SHA-256 matches the sidecar. The extracted Electron executable, application archive and compiled backend matched the corresponding generated files byte for byte. The installer and its checksum are local generated artifacts.

## Checkpoints and Day 7

| Commit | Milestone |
| --- | --- |
| `d1407f1` | Financial foundation and customers |
| `c0671c4` | Checkout, receivables and refunds |
| `e21c255` | Supplier payables |
| `6a23c64` | Cash, expenses and mandatory financial scenario |
| `ee3fdd6` | Retail and wholesale pricing |
| `0eb070a` | Quotations, reservations and advances |

Day 7 covers installed-workstation registration and upgrade, the full operator workflow, hardware scanner and printer checks, and hands-on recovery drills. Financial Reports covers journal-recorded activity. Earlier invoices and purchases remain available through their existing views, and unverified historical balances require reconciliation. See [Day 6 scope](DAY6.md) and the [business operations guide](BUSINESS_OPERATIONS_GUIDE.md).

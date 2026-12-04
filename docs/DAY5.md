# SmartRetail Day 5 offline retail

The Day 5 branch `feature/day5-offline-desktop` adds offline retail operation to the Windows desktop app. The existing installer is `SmartRetail-Setup-0.2.1.exe`. The branch includes subsequent safety fixes described in the [verification report](DAY5_TEST_REPORT.md).

## Architecture

- Desktop Real Store defaults to managed SQLite under `%LOCALAPPDATA%\SmartRetail\app\data\smartretail.db`. Demo Mode always initializes its own `demo\data\smartretail_demo.db` and uses separate backup, staging, and export locations. Web mode uses PostgreSQL through `DATABASE_URL`.
- SQLite applies foreign keys, WAL, and `synchronous=FULL` on file-backed connections. SQLAlchemy's shared transaction helper starts writes with `BEGIN IMMEDIATE` and handles transient lock retries. PostgreSQL retains its row locks.
- Alembic revision `0005` rebuilds the affected SQLite tables, normalizes legacy UUIDs, and converts legacy amounts once using `Decimal`. SQLite stores money in paise, weighted average unit cost in units of ₹0.0001, and rates in basis points. PostgreSQL uses `NUMERIC`. Checkout and returns use server-calculated amounts and preserve invoice snapshots.
- The setup wizard records store configuration, the first administrator, and a one-time recovery code. Initialized stores with a missing or damaged database enter recovery. The runtime preserves separate JWT signing keys through Windows DPAPI, rate-limits offline recovery, and revalidates user role and session version.
- The SQLite Online Backup API creates consistent snapshots with SHA-256 sidecars. Desktop offers manual snapshots and a catch-up check at launch. Electron's restore flow uses a separate maintenance process after stopping FastAPI.

## Readiness

The checked-in backend, frontend, and desktop suites pass on the reviewed source. The confirmed HTTP restore failure and open native restore authorization and interrupted-swap concerns hold the merge. The Day 5 test report records the user's installer checks, artifact verification, and the acceptance work deferred to Day 7.

- [Day 5 verification report](DAY5_TEST_REPORT.md)
- [Database and SQLite architecture](SQLITE_ARCHITECTURE.md)
- [Financial precision rules](FINANCIAL_PRECISION.md)
- [First-time setup](FIRST_TIME_SETUP_GUIDE.md)
- [Backup and restore](BACKUP_RESTORE_GUIDE.md)
- [API endpoints](API_CONTRACT.md)
- [Desktop build guide](DESKTOP_BUILD_GUIDE.md)

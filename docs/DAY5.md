# SmartRetail Day 5 offline retail

Version `0.2.2` completes the stabilization of the Day 5 offline Windows application. The Day 5 branch is `feature/day5-offline-desktop`. Real Store uses managed SQLite by default and Demo Mode uses its own SQLite workspace. Web mode retains PostgreSQL.

## Stabilization

- HTTP restore authorizes an active administrator in a tracked session and closes that session before exclusive maintenance. It rejects new database operations during the drain, blocks overlapping restores, and releases maintenance after success or timeout.
- Native restore uses a Main-only backend authorization endpoint and a one-use permit. Initialized stores require the current administrator. Missing or corrupt ledgers require a verified backup administrator. Import into an unused workspace also requires typed confirmation.
- SQLite restore checks the verified candidate against the destination ledger's identity and environment, obtains exclusive ownership, checkpoints through SQLite, and retains a verified safety snapshot before replacement. A durable progress file and session epoch protect restart recovery and revoke earlier authentication.
- Exact monetary types remain unchanged. SQLite keeps integer paise, four-place unit cost, and integer basis points. PostgreSQL uses numeric types and the same Decimal calculations.
- The Windows package uses Electron `45.6.1` and Zod `4.6.7`. The NSIS application ID and AppData preservation settings remain compatible with the prior installer.

## References

- [Verification, installer, and acceptance status](DAY5_TEST_REPORT.md)
- [Backup and restore state machine](BACKUP_RESTORE_GUIDE.md)
- [Desktop security and process boundaries](DESKTOP_ARCHITECTURE.md)
- [SQLite architecture](SQLITE_ARCHITECTURE.md)
- [First-time setup](FIRST_TIME_SETUP_GUIDE.md)
- [Financial precision](FINANCIAL_PRECISION.md)
- [Windows build guide](DESKTOP_BUILD_GUIDE.md)

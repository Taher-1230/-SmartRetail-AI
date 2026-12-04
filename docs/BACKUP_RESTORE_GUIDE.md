# SmartRetail offline backup and restore

Managed desktop SQLite creates consistent snapshots with SQLite's Online Backup API. A managed snapshot includes a `.db.meta.json` sidecar with its SHA-256 checksum, environment, database instance ID, schema revision, and record counts. Keep these two files together when copying a backup. Treat the files as private store data.

## Creating and verifying a backup

- In an initialized store, an administrator can create a snapshot under **System → Backup and Restore → Create Backup Now**. The optional external folder is a secondary copy. Automatic catch-up runs on application launch when enabled and the last backup predates the current UTC date.
- Real Store backups are kept under `%LOCALAPPDATA%\SmartRetail\app\backups`. Demo backups are under `app\demo\backups`. Their workspaces use separate databases, metadata, restore authorization, and session state.
- **Verify** checks a copy of the selected file under the workspace staging directory. Restore uses those same validated bytes. Verification checks the checksum when a sidecar is present, SQLite integrity, foreign keys, the SmartRetail schema and required columns, the environment, the database instance ID, and the initial administrator. Select standalone snapshots. A live database and its WAL files belong together.
- SmartRetail 0.3.0 accepts initialized v0.2.2 snapshots at revision `0005_day5_sqlite_and_offline_ops` and 0.3.0 snapshots at revision `0011_day6_wedding_orders`. A v0.2.2 source is verified independently and migrated in staging. The original checksum authenticates the selected source and the migrated digest identifies the installed replacement.
- Day 6 snapshot counts cover customers, journal records, allocations, reconciliations, expenses, cash sessions, order records and price tiers. Upgrade preserves the safety snapshot and verifies the environment, store identity and legacy counts before swapping files.

## Authorizing a restore

1. In **Settings**, sign in as an active administrator, choose a snapshot for the current store, and type `RESTORE`. The current ledger and the backup must have the same database instance ID. Backups from another workspace are rejected.
2. If the original ledger is missing or corrupt, the recovery screen asks for the email and password of an administrator in the verified snapshot. Use the password as it was when the snapshot was created. The restored backup must match the existing workspace's recorded identity.
3. To move the business to a new computer, open **Restore Backup** during first-time setup in an unused Real Store workspace. Verify the backup, enter the backup administrator credentials, and type `RESTORE` to authorize importing that ledger. Restore preserves the original store identity. An initialized workspace cannot be used for this import.

Electron Main validates the calling frame and resolves managed paths or the file selected in the native picker. The backend authorizes the session or the backed-up administrator and issues a short-lived, single-use permit bound to the launch token, workspace, source path, and verified checksum. The maintenance executable checks the permit under the ledger lock after FastAPI shuts down. A revoked or expired administrator session cannot authorize the swap. The trusted authorization route is reserved for Electron Main.

## Restore state and restart recovery

| Stage | Durable state and behavior |
| --- | --- |
| Quiesce | HTTP restore authenticates with a tracked request session, closes it, blocks new database work, and drains admitted operations. Native restore waits for graceful backend exit. The OS lock excludes another backend or maintenance process for the same ledger. A timeout preserves the active database and releases the HTTP maintenance gate. |
| Prepare | The service verifies the detached candidate, checks target identity, and tells SQLite to checkpoint its WAL and leave WAL mode before replacing files. If another connection prevents exclusive access, the restore is refused. The service verifies a pre-restore SQLite safety snapshot. For an already-corrupt standalone file it preserves the original bytes as a forensic copy. |
| Record and replace | `config/restore-pending.json` records the original and replacement digests and the reference to the safety snapshot. A new durable session epoch invalidates pre-restore JWTs. The checked replacement is swapped into the live path atomically, with write-through requested on Windows. |
| Verify and reopen | The service checks the installed digest, ledger identity, schema, integrity, and foreign keys. It updates the initialization record, retires the progress file, and reopens on the next request or process restart. SQLite returns to WAL mode on the next application connection. |
| Recover on startup | Matching bytes identify whether the swap happened. Startup can keep the valid original, finalize the verified replacement, or install a verified staged candidate or safety snapshot if the target is missing. Unexpected file changes, unrecognized legacy progress records, or unexplained sidecars are preserved and leave the workspace in recovery. |

**Preserve the managed files if recovery stops.** The restore implementation delegates checkpointing to SQLite and leaves unresolved WAL, SHM, and journal files in place. Keep the safety snapshot and recorded progress with the ledger until recovery is resolved. See the [Day 5 verification report](DAY5_TEST_REPORT.md).

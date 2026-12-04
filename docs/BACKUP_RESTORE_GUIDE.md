# SmartRetail — Offline Backup & Atomic Restore Guide

SmartRetail uses SQLite's **Online Backup API** (`sqlite3.Connection.backup()`) with SHA-256 verification. The [Day 5 verification report](DAY5_TEST_REPORT.md#findings-that-prevent-a-merge) documents the restore limitations. Use a disposable ledger to verify restore behavior.

---

## 1. Where Backups Are Stored

| Environment | Primary Managed Backups Directory | Optional Secondary Directory |
| --- | --- | --- |
| **Production (Installed App)** | `%LOCALAPPDATA%\SmartRetail\app\backups\` | Admin-configured `customBackupDir` (e.g., USB drive / `D:\SmartRetailBackups`) |
| **Isolated Demo Mode** | `%LOCALAPPDATA%\SmartRetail\app\demo\backups\` | Not shared with production |

Each backup creates:
- `smartretail-<environment>-<trigger>-<UTC timestamp>-<id>.db`
- A corresponding `.db.meta.json` sidecar containing the snapshot SHA-256 and ledger metadata.

Common trigger values include `MANUAL`, `CATCH_UP`, `PRE_MIGRATION`, and `PRE_RESTORE`.

---

## 2. Creating & Automating Backups

1. **Automatic Launch Backup & Catch-Up (`autoBackupEnabled = true` by default):**
   - Runs at desktop startup via `backup_service.maybe_run_catchup_backup` when the last backup predates the current UTC date.
   - Automatically copies to `customBackupDir` if configured and accessible.
   - Applies automatic retention to managed catch-up and automatic snapshots. The default is `14`. Manual and pre-restore snapshots are outside that pruning path.
2. **Manual Backup Anytime (Admin Only):**
   - Open **Settings → Local SQLite Backups, Staged Restore & Environment Mode → Create Backup Now**.
   - Click **Browse** next to **External Backup Folder** to select a USB drive or external folder via native Windows Explorer dialog, then click **Save Policy**.

---

## 3. Verifying a Backup Without Modifying Live Data

- **In UI:** Click **Verify** beside any local snapshot (`POST /api/backups/verify`) or **Verify & Restore External .db File...** (Electron native file picker → `--verify-backup`).
- SmartRetail copies the candidate file into `staging/`, checks:
  1. SHA-256 checksum (if sidecar JSON exists).
  2. Valid SQLite 3 database header (`SQLite format 3`).
  3. `PRAGMA integrity_check` (`ok`) and `PRAGMA foreign_key_check` (`0` violations).
  4. Environment match (`production` backups cannot restore into `demo`, and `demo` backups are rejected in `production`).
  5. Alembic `alembic_version` and `store_settings.db_instance_id` compatibility.
  6. Core business table existence (`users`, `store_settings`, `products`, `sales`) and live record counts.

---

## 4. Exclusive Staged Atomic Restore Workflow

The desktop path stops the local backend before starting its maintenance process.

1. **User Confirmation:** Admin selects a verified local snapshot or external `.db` file and must explicitly type `RESTORE` (plus confirm cross-instance checkbox if moving from another computer).
2. **Engine Shutdown & Session Wipe (`desktop/src/ipc-handlers.ts`):**
   - Electron Main stops the local FastAPI process cleanly via `POST /_internal/shutdown` (verified zero child locks remain).
   - Clears `HttpOnly` auth cookies in Electron session storage so pre-restore sessions cannot persist.
3. **Exclusive Staged Swap (`desktop_entry.py --restore-file` → `execute_staged_atomic_restore`):**
   - Re-verifies the candidate inside `staging/`.
   - Saves a **Pre-Restore Safety Backup** (`PRE_RESTORE`) of the current live database before touching it.
   - Writes `config/restore-pending.json` crash-recovery sentinel, swaps the staging file atomically onto `smartretail.db` (removing stale `-wal`/`-shm` sidecars), updates `db-state.json`, invalidates active user `token_version`s if needed, and removes `restore-pending.json`.
   - Startup detects `restore-pending.json` and attempts to reconcile a staged or previous database. The interrupted-swap behavior with WAL sidecars remains an open Day 5 finding.
4. **Clean Restart:** Electron starts FastAPI again cleanly and prompts administrator sign-in against the restored data.

---

## 5. Missing or Damaged Database Recovery (`RecoveryScreen`)

If `smartretail.db` is missing or fails startup integrity checks after initial setup (`db-state.json` confirms prior initialization), SmartRetail enters `recovery_required` instead of silently creating a blank database. Follow the on-screen **Database Recovery Required** screen to restore the latest verified AppData backup or browse an external USB `.db` backup.

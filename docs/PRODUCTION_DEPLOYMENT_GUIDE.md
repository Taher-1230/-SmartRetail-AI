# Janta Creation production deployment

Use this guide after the release is accepted. Keep the signed-off acceptance record, installer version and trusted SHA-256 together.

## Before installing or upgrading

1. Complete the [manual acceptance guide](DAY7_MANUAL_ACCEPTANCE.md) and [hardware checklist](HARDWARE_SETUP_GUIDE.md) on the intended workstation or a matching isolated Windows setup.
2. Check Windows version, available disk space and the Windows account intended to operate SmartRetail. For an existing installation, inspect its actual data root in Settings. Default installed Real Store uses `%LOCALAPPDATA%\SmartRetail\app\data\smartretail.db` and Demo uses a separate subtree.
3. As the current administrator, make a verified backup before upgrading. Keep the database file and its metadata together in a protected destination. Practice recovery in the disposable workspace first. Record representative transactions, inventory and the register state for comparison.
4. Close SmartRetail normally and confirm the local backend has stopped. Compare the candidate’s SHA-256 with the value in the release report before launching the installer.

## First use or in-place upgrade

1. Install using the operating Windows account. Use the existing SmartRetail installation location for an in-place upgrade. Keep AppData.
2. Start SmartRetail and choose Real Store. For a fresh store use the actual approved business name, contact details and GST registration status. Set unique administrator and employee credentials. Store the one-time recovery code in the shop’s private recovery records.
3. On upgrade, verify the stored business identity, users, prior invoices, supplier obligations, physical stock, and snapshot listing. Older documents remain visible through Transactions and Purchases. Enter legacy opening balances only when the owner can verify them.
4. Configure the actual printer forms and default devices. Import the reviewed catalogue using preview and confirm. Check the opening quantities with a physical count and enter the opening cash float.
5. Review invoice numbering, item tax setup and price rules, test the first invoice and verify the exported document. Confirm staff permissions, train on Udhaar, refunds, supplier settlements, and register closing, and record where the day-end reports are kept.

## Daily operation and recovery

Review closing cash, verified customer and supplier balances, and scheduled backup status. Keep an independent backup under staff-controlled access. Test restoring a recent copy periodically on an isolated workspace.

If upgrade or opening reports recovery required, pause financial posting. Keep the ledger, sidecars, logs, and existing backups. Record the installed app version and review the [restore workflow](BACKUP_RESTORE_GUIDE.md). Use the application's recovery workflow with a verified compatible backup and administrator credentials. An older binary must only be exercised with its own compatible detached copy. Avoid copying an older snapshot into the active ledger path by hand.

# Known limitations

## Release and workstation acceptance

- The 1.0.0 release candidate requires operator acceptance before shop use. Installed Windows registration and in-place installer upgrade, a full Windows restart, and printer and scanner checks require an isolated Windows account or VM and the intended hardware.
- The Windows installer is unsigned unless the release report records an Authenticode signature. Windows can show a SmartScreen prompt. Verify the published checksum against a trusted copy of the report.
- App startup and catalogue screens still bootstrap a full inventory payload. The measured large-catalogue results are in the performance report. The worst workstation and longest actual business history need user acceptance.

## Business operations

- Financial Reports covers journal-recorded activity. The date-range report and exports identify historical invoices that remain in Transactions. In exported `smartretail_sales.xlsx` workbooks, returns appear on a dedicated `Returns & Refunds` sheet and net totals reconcile returns alongside each invoice. Verify old supplier obligations and customer opening balances against records before treating them as settled or due.
- Administrator POS manual unit-price overrides remain intentionally supported for negotiated pricing; entering a line total in the per-unit override box multiplies by quantity, so POS now displays an explicit `Unit ₹ × Qty = Line ₹` breakdown and warns when an override exceeds `2×` catalog price.
- Cash, UPI, card and bank entries record amounts handled outside SmartRetail. The app does not confirm bank transfers or initiate payouts. Count the till and verify the actual payment before posting tender.
- Inventory valuation uses weighted average cost. The operational reports do not replace statutory accounting or tax filings.
- Real Store and Demo have separate data and credentials. Use an alternate temporary Real Store workspace for manual acceptance.

## Recovery and compatibility

- SQLite backup files contain store data and are not encrypted by SmartRetail. Protect the destination and use encrypted removable media where appropriate. Backup checksum metadata supports integrity validation.
- SQLite is a single-device offline store. PostgreSQL remains supported for configured web mode. The Day 7 live parity check uses a disposable loopback database.
- Windows driver behavior, sheet alignment, printable widths and scanner key mappings vary by workstation and media.

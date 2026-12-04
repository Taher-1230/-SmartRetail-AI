# Financial journal

SmartRetail records operational financial events in a balanced journal. Each header identifies the operation, source record, recording user, business date and, when applicable, customer or supplier. PostgreSQL locks the store's financial settings row before financial writes acquire document or stock locks. File-backed SQLite acquires the writer reservation with `BEGIN IMMEDIATE`.

## Posted records

Each posting holds a distinct debit and credit account and shares a single positive amount. Posting rows are inserted before their header in the same transaction. The deferred foreign key requires the header at commit. Database triggers require at least one posting when sealing the header, block additional postings after sealing, and prevent edits or deletes. Source type, source ID, and event type uniquely identify a financial event. An exact reversal posts the original amounts with debit and credit exchanged and references the original entry.

A payment represents one recorded tender. Payment allocations associate that amount with its source invoice, return, or verified opening balance. The service validates the sum of the allocations before recording the payment and journal entry in the caller's transaction. Operations record their idempotency key, environment, payload fingerprint, and result ID in the same transaction as the business and journal records.

Amounts use integer paise on SQLite and PostgreSQL `NUMERIC(12, 2)`. Business arithmetic uses `Decimal`. Inventory weighted average costs retain four decimals. Use Asia/Kolkata for effective business dates and UTC for recorded timestamps.

## Historical balances

The v0.2.2 migration preserves invoices, stock, costs, store identity, and administrator accounts. It adds empty journal and payment tables and the default disabled credit policy. Historical purchases have an unknown settlement status until verified. A recorded opening balance uses the opening balance account to establish a verified receivable or payable without recording a tender. Reconciliation preserves the source reference, reason, effective date, administrator, and revision chain.

An administrator can supersede an opening balance before funds are allocated. A correction reverses the prior amount in the journal and records the new verified amount. Evidence of historical settlement can establish a zero outstanding amount. The reconciliation history remains visible in either case.

Desktop upgrade and restore migrate a detached copy before it replaces the active ledger. The backup source checksum still binds the restore authorization. The installed file has its own checksum after migration. Both startup upgrade and restore verify the migrated identity and legacy table counts before the swap.

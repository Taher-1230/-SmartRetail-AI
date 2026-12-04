# Financial journal

SmartRetail records operational financial events in a balanced journal. Each header identifies the operation, source record, recording user, business date and, when applicable, customer or supplier. PostgreSQL locks the store's financial settings row before financial writes acquire document or stock locks. File-backed SQLite acquires the writer reservation with `BEGIN IMMEDIATE`.

## Posted records

Each posting holds a distinct debit and credit account and shares a single positive amount. Posting rows are inserted before their header in the same transaction. The deferred foreign key requires the header at commit. Database triggers require at least one posting when sealing the header, block additional postings after sealing, and prevent edits or deletes. Source type, source ID, and event type uniquely identify a financial event. An exact reversal posts the original amounts with debit and credit exchanged and references the original entry.

A payment represents one recorded tender. Payment allocations associate that amount with its source invoice, return, or verified opening balance. The service validates the sum of the allocations before recording the payment and journal entry in the caller's transaction. Operations record their idempotency key, environment, payload fingerprint, and result ID in the same transaction as the business and journal records.

Amounts use integer paise on SQLite and PostgreSQL `NUMERIC(12, 2)`. Business arithmetic uses `Decimal`. Inventory weighted average costs retain four decimals. Use Asia/Kolkata for effective business dates and UTC for recorded timestamps.

## Sales and returns

A sale debits receivables for the invoice total and credits revenue and collected GST separately. Initial tenders and later collections credit receivables and debit the respective tender account. Returns debit revenue and collected GST and credit the invoice's outstanding balance first. Remaining amounts credit refunds payable until recorded payouts settle that liability.

Checkout calculates COGS from four-decimal item cost snapshots and posts each line rounded to paise. Partial returns apportion the original rounded line COGS cumulatively. This preserves the exact full reversal across multiple resellable returns. The inventory continues to retain four-decimal WAC. A damaged return preserves the original COGS.

## Purchases and settlements

Confirming a purchase debits inventory for acquisition cost excluding separately recorded purchase tax and credits supplier payables for the invoice total. The stock quantity, four-decimal weighted average cost, purchase, and initial payments commit together. A rounded valuation difference is posted against the cost rounding account.

Later supplier payments debit the payable account and credit the tender recorded by the administrator. Allocation rows show which supplier bills the payment settles. Supplier statements report verified outstanding amounts and identify historical bills awaiting reconciliation. Payment vouchers list the allocated purchases.

## Expenses and cash register

Operating and capital expenses debit separate accounts and credit the actual recorded tender. A correction references the original expense and reverses its exact journal lines. Opening the register records the starting balance. Later cash postings carry the open session ID, so collections, expenses, refunds and supplier payments contribute once to physical cash. UPI, card and bank tenders use their own accounts.

Register variance is the counted amount minus the sum of opening cash and net cash postings tied to the session. Each closing stores its expected and counted cash, the audit actors and notes. Corrections to closed sessions are new movements linked to the original session.

## Quotations and orders

Quotation lines persist their quoted product data, prices, tax, discounts and totals. Order states hold stock only while confirmed or ready. Reservation confirmation and invoice conversion take the same financial and product locks as POS. The database stores one final invoice reference per completed order.

Advance payments debit the recorded tender and credit the advance liability. Cancellation reverses that liability by recording the actual refund. Final invoicing applies the advance with a distinct posting that debits the advance liability and credits the invoice receivable. The sale, application, stock deduction and status change share one transaction.

## Historical balances

The v0.2.2 migration preserves invoices, stock, costs, store identity, and administrator accounts. It adds empty journal and payment tables and the default disabled credit policy. Historical purchases have an unknown settlement status until verified. A recorded opening balance uses the opening balance account to establish a verified receivable or payable without recording a tender. Reconciliation preserves the source reference, reason, effective date, administrator, and revision chain.

An administrator can supersede an opening balance before funds are allocated. A correction reverses the prior amount in the journal and records the new verified amount. Evidence of historical settlement can establish a zero outstanding amount. The reconciliation history remains visible in either case.

Desktop upgrade and restore migrate a detached copy before it replaces the active ledger. The backup source checksum still binds the restore authorization. The installed file has its own checksum after migration. Both startup upgrade and restore verify the migrated identity and legacy table counts before the swap.

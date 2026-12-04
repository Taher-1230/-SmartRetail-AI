# Day 6 progress

Work is on `feature/day6-business-management` from Day 5 commit `acdabc11786a14ef87f830d6d150c5de80490251`. The approved release is 0.3.0. Main requires final report approval before merge.

## Milestones

1. Finance foundation, customers, 0.2.2 recovery compatibility, and legacy reconciliation.
2. Udhaar, split tenders, collections, statements, returns and refunds.
3. Supplier payables and vouchers.
4. Expenses, register closing, and financial reports.
5. Wholesale pricing and overrides.
6. Quotations, orders, reservations, advances, and conversion.
7. Regression verification, documentation, and Windows package.

## Milestone 1 checkpoint

Revision `0006_day6_finance` adds customer profiles, financial settings, immutable journal and request records, tender and allocation tables, and revisioned legacy reconciliation. The customer screen supports search, create, edit, deactivation, store credit defaults, and administrator opening-balance reconciliation. The purchase screen exposes administrator reconciliation for historical purchases.

The file-backed suite exercises a ledger created with the v0.2.2 revisions, staged upgrade and restore, failed migration preservation, reconciliation retries and correction, authorization, and immutable postings. The existing PostgreSQL and SQLite parity test now also checks exact opening-balance journal storage. Backend regression verification passed 66 tests with PostgreSQL 17 on a disposable loopback server. Frontend lint and build passed with 21 tests. Desktop lint and build passed with 16 tests. Backend deprecation warnings and the frontend bundle-size warning remain. The full financial acceptance scenario and compiled v0.3.0 verification await the operational features.

## Milestone 2 checkpoint

Revision `0007_day6_receivables` adds payment due dates, approved credit exceptions, exact invoice cost snapshots, and the return receivable split. POS records full, split, partial and unpaid transactions. The Udhaar screen exposes receipts, statements, overdue totals and history. Returns apply an invoice credit before making the remaining amount refundable.

Backend verification passed 70 tests, including the live PostgreSQL parity run. The 10 targeted foundation and receivables tests passed again after adding invoice tender details. Frontend lint and build passed with 21 tests. Desktop lint and build passed with 16 tests, including the existing print validation suite. Tests cover duplicate retries, competing credit and collection requests, payment failure rollback, and four-decimal WAC posting and return rounding.

## Milestone 3 checkpoint

Revision `0008_day6_payables` adds supplier due dates and a marker for purchase finance recorded after upgrade. Confirmed purchases post inventory and payable entries. Initial and later supplier payments use the same allocations and journal. The supplier account screen shows historical unknowns, verified outstanding and overdue amounts, payment history, statement exports and PDF vouchers.

The purchase tests exercise failed initial payments, competing payment allocations, retry safety, and payments on verified historical balances. The full backend suite passed 72 tests with live PostgreSQL parity, and frontend lint, build and all 21 tests passed.

Next step is Milestone 4. Add expenses, cash register sessions, financial reporting, and the mandatory full financial acceptance scenario on both database engines.

The journal uses paired debit and credit postings with a shared exact amount. Posted references and histories are immutable. Physical cash is a separate reporting dimension. Legacy reconciliation records verified amounts with audit evidence and creates no historical tender.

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

## Milestone 4 checkpoint

Revision `0009_day6_cash_expenses` adds operating and capital expense records, expense reversals, immutable register sessions and classified cash movements. Business reports separate posted revenue, COGS, expenses, receivables, payables, inventory valuation and tender flows. Reports mark physical cash as incomplete when tracking is disabled.

The mandatory scenario passed on file-backed SQLite and a fresh isolated PostgreSQL 17 database. Both returned revenue INR 4,500, COGS INR 3,000, gross profit INR 1,500, operating expenses INR 300, estimated operating profit INR 1,200, customer receivables INR 1,000, supplier payables INR 10,000, 17 units, inventory valuation INR 17,000, and expected physical cash INR 6,200. Journal debits and credits matched. The SQLite backup test restored the closed register, expense, invoice and purchase, and all four payment allocations. The full backend suite passed 75 tests, including both PostgreSQL parity runs. Frontend lint and build passed with 21 tests.

## Milestone 5 checkpoint

Revision `0010_day6_pricing` adds MRP, wholesale prices and thresholds, quantity tiers, employee discount limits, and immutable sale pricing sources and approvals. Products has an administrator pricing editor. POS requests a pricing preview for wholesale customers and administrator overrides and rejects changed totals at checkout. Pricing tests cover precedence, MRP, authorizations and price snapshots. The full backend suite passed 77 tests with PostgreSQL and restored SQLite coverage. Frontend lint, build and all 21 tests passed.

## Milestone 6 checkpoint

Revision `0011_day6_wedding_orders` adds quotations, orders, immutable line snapshots, advance payments and order history. Quotation creation works with insufficient stock. Confirmation reserves available stock, and both POS and manual stock reduction check reservations. Advances are liabilities until converted or refunded. Final conversion uses the agreed terms and current inventory cost.

The three focused file-backed tests passed for oversize quotes, competing confirmations, reserved-stock enforcement, duplicate conversion, restoration, and cancellation refunds. The full regression gate passed 80 backend tests with PostgreSQL parity and 21 frontend tests. Frontend lint and build passed.

## Milestone 7 checkpoint

Final verification passed 82 backend tests with live PostgreSQL and file-backed SQLite, 21 frontend tests, and 16 desktop tests. Windows packaging and the final extracted-payload smoke test passed, including actual v0.2.2 Real Store and Demo ledgers and authorized native and HTTP recovery. The checksum, audit findings and acceptance scope are in the [Day 6 verification report](DAY6_TEST_REPORT.md).

Day 7 starts with the operator acceptance and installed-workstation checks. The Day 6 feature branch is the review target.

The journal uses paired debit and credit postings with a shared exact amount. Posted references and histories are immutable. Physical cash is a separate reporting dimension. Legacy reconciliation records verified amounts with audit evidence and creates no historical tender.

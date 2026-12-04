# SmartRetail Day 6

Day 6 extends the v0.2.2 offline retail baseline with operational finance for Janta Creation. It maintains the Windows application ID and managed AppData paths and supports the same operations on SQLite and PostgreSQL.

## Business workflows

- **Customers and Udhaar** support searchable customer records, store credit defaults, explicit customer credit policies, split tenders, collections, statements, audited credit exceptions, and returns that apply outstanding credit before a refund.
- **Supplier accounts** support unpaid, partially paid and paid receipts, due dates, allocated payments, vouchers, and verified historical settlement. Receipts update stock and weighted average cost once.
- **Expenses and the cash register** support classified expense records and reversals, cash opening and closing, owner and till movements, daily variances, current balances, and dated financial reports. Recorded payment methods remain visible individually.
- **Pricing and orders** support wholesale thresholds and tiers, MRP, authorized price adjustments, printable quotations, confirmed reservations, advance payments, cancellation refunds, and one-time invoice conversion with the original customer and pricing details.

[Business operations guide](BUSINESS_OPERATIONS_GUIDE.md) · [Customer credit](CUSTOMER_CREDIT_GUIDE.md) · [Cash register](CASH_REGISTER_GUIDE.md)

## Permissions

| Operation | Administrator | Employee |
| --- | --- | --- |
| Browse and create a retail customer | Yes | Yes |
| Edit a customer, set policies, or reconcile an opening balance | Yes | Restricted |
| Checkout and prepare a quotation | Yes | Yes, with configured discount and credit rules |
| Approve credit or override a price | Yes, with a reason | Restricted |
| Record a collection | Yes | Requires the store setting |
| Confirm purchases and record supplier payments | Yes | Restricted |
| Operate the register and record expenses | Yes | Requires the corresponding store setting |
| Record owner or register corrections and reverse expenses | Yes | Restricted |
| Confirm, cancel, receive advances or invoice orders | Yes | Restricted |
| Record returns or refunds and read financial reports | Yes | Restricted |

## Data and release

The paired journal posts business records, inventory changes and payment allocations atomically. SQLite stores monetary values in integer paise and WAC in units of INR 0.0001. PostgreSQL uses the corresponding exact numeric types. Historical purchases require evidence before a payable can be established. Managed startup and restore stage eligible v0.2.2 files before replacing a ledger.

Use the [architecture](FINANCIAL_LEDGER_ARCHITECTURE.md), [migration reference](DATABASE_SCHEMA.md), [API contract](API_CONTRACT.md) and [test report](DAY6_TEST_REPORT.md) for technical review. Day 7 covers comprehensive operator acceptance, physical scanners and printers, and installed-workstation upgrades. Optional attachments, custom procurement, partial order fulfillment, cloud synchronization, multi-computer operation, payment gateways, machine learning, and statutory accounting are deferred.

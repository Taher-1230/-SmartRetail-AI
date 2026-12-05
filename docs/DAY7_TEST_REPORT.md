# SmartRetail Day 7 verification report

The source baseline is the published Day 6 commit `70b28aea8d4dfad085c71a1cb7208c84d54d9af0` on `feature/day6-business-management`. GitHub reported `acdabc11786a14ef87f830d6d150c5de80490251` for `main`. Testing uses disposable Real Store and Demo roots and a separately initialized PostgreSQL 17.12 loopback cluster. See [Day 7 scope](DAY7.md) for the changes.

## Regression and financial evidence

The Day 6 baseline rerun passed 82 backend checks, including the ten-value financial scenario on both SQLite and PostgreSQL. Final counts and the candidate smoke results are recorded against the release candidate below.

The Day 7 reconciliation scenario uses five sales, one resellable return, one supplier receipt, supplier payment, one partial customer collection, one expense, a cancelled wedding order with refunded advance and one invoiced wedding order. The expected values and inventory quantities are in the [manual acceptance guide](DAY7_MANUAL_ACCEPTANCE.md). Existing tests exercise duplicate requests, concurrent credit collections and supplier payments, inventory and reservation races, failed writes and interrupted restore checkpoints.

## Candidate checks

Package, renderer, performance, recovery and security evidence is recorded after running against the candidate. Installation registration and upgrade through the NSIS installer, Windows restart, physical hardware and operator acceptance require sign-off in the [manual acceptance guide](DAY7_MANUAL_ACCEPTANCE.md).

# SmartRetail Day 7 release candidate

Day 7 starts from the published Day 6 commit `70b28aea8d4dfad085c71a1cb7208c84d54d9af0` on `feature/day6-business-management`. The current release candidate is Windows x64 `1.0.0-rc.2` (stabilized from `1.0.0-rc.1`) with application ID `com.jantacreation.smartretail`. The schema remains at the Day 6 Alembic head `0011_day6_wedding_orders`. Fresh workspaces, `1.0.0-rc.1` upgrades, and `v0.2.2` upgrades use the existing migration and detached-restore paths.

| Area | Change |
| --- | --- |
| Financial reporting | Set-based receivable and payable aging preserves payment allocations, return credits, applied advances and the latest reconciliation revision. Inventory valuation reads stock and exact cost directly. Reports and their exports explain historical invoice exclusions and unverified purchases. |
| Cashier workflows | The inventory response supplies physical stock and sellable stock after reservations. POS and invoice previews show paise and wrap the basket item name. Dashboard periods and trend buckets use Asia/Kolkata, with exclusive upper bounds. |
| Desktop lifecycle | The backend acknowledges an authenticated shutdown from the event loop. Native restore requires a zero exit code before maintenance. The UI static server closes its sockets at application quit. The static server rejects invalidly encoded paths. |
| Documents | Native A4, 58 mm and 80 mm invoice PDFs and 40×25 mm and 50×25 mm label PDFs use explicit page sizes. Long invoice metadata wraps. Receipt reports and heavier routes load their frontend bundles when requested. |
| Packaging | The candidate keeps the existing application ID, uses an updated build-only tar dependency, and emits a versioned installer and SHA-256 sidecar. |

## Release evidence

- [Automated results, installer checksum and release gate](DAY7_TEST_REPORT.md)
- [Performance measurements and methodology](PERFORMANCE_REPORT.md)
- [Security review and build-only advisory disposition](SECURITY_REVIEW.md)
- [Fictional manual acceptance worksheet](DAY7_MANUAL_ACCEPTANCE.md)
- [Printer and scanner setup](HARDWARE_SETUP_GUIDE.md)
- [Known limitations](KNOWN_LIMITATIONS.md)
- [Production deployment and rollback](PRODUCTION_DEPLOYMENT_GUIDE.md)

The feature branch is the review target. User acceptance, installed-workstation checks and physical hardware results are the production release gate.

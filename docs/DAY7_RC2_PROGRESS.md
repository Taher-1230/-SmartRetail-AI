# SmartRetail Day 7 RC.2 Stabilization Progress

**Branch:** `feature/day7-release`
**Previous RC.1 Checkpoint:** `10629c3be3b05e6c69397a83a36803a6452994c1`
**Target Release Candidate:** `1.0.0-rc.2`

## Milestones

| Phase | Scope | Status | Notes |
| --- | --- | --- | --- |
| 1. Inspection & Diagnosis | Inspect repo, docs, BUG-001..007, ISSUE-006, offline/hardware readiness | Done | Completed codebase & schema inspection. Root causes verified for BUG-001..005, BUG-007, offline readiness (`0` external CDNs/fonts), and ISSUE-006 pricing path. |
| 2. Fix BUG-001, BUG-002, BUG-003, BUG-007 | Recovery clipboard IPC, empty-category guidance + return flow, environment-aware labels, tooltip + avg label | Done | Added trusted `desktop:copyText` IPC + manual fallback across all 3 recovery copy views; empty-category banner + Create Category / Return to Products workflow; SQLite/Demo/PG-aware UI labels; fixed Overview Recharts tooltip `'Revenue'`/`'Gross Profit'` + explicit `Avg gross bill (excl. tax)` labels. |
| 3. Fix BUG-004 & BUG-005 | Invoice PDF data contract normalization (IPC + web/return/order), styled Sales + Returns XLSX workbook | Done | Normalized Decimal strings in `PrintPayloadSchema`, `desktopDocumentPayload.ts`, `InvoicePrintModal`, `BarcodePrintModal`, and `pdfInvoice.ts`; added Return Credit Slip PDF export; styled Sales + Returns XLSX workbook with currency/date formatting and reconciliation columns. |
| 4. ISSUE-006 Investigation & POS Guardrails | Verify POS qty 1-5 pricing, repeated scans, overrides, Clear Cart state reset, unit vs line total clarity | Done | Verified backend & frontend POS totals for qty 1-5 and repeated scans; cleared stale `overrides`/`pricingOpen`/`priceReason` on item removal/Clear Cart; clarified `Unit ₹ × Qty = Line ₹` and added >2× price override warning; added backend + frontend tests. |
| 5. Offline & Hardware Readiness + Regressions | Verify offline assets, software Code 128 decode, full pytest/PG parity/Vitest/lint/builds/audits | Done | Confirmed `0` external CDN/font/runtime URLs in `frontend/dist`; software Code 128B decode verified (`JC-100001`, `D7-TEST-40X25`); `pytest backend/tests` (`84 passed, 2 skipped`) + live PG 17.12 parity (`2 passed`, exact totals); `frontend` lint/`27` Vitest/build; `desktop` lint/`19` Vitest/build; `11` Electron `printToPDF` samples; `pip-audit` & `npm audit --omit=dev` returned `0` vulnerabilities. |
| 6. Build RC.2, Verify Upgrade & Docs | Package `build/day7-rc2/SmartRetail-Setup-1.0.0-rc.2.exe`, test RC.1 -> RC.2 upgrade, update docs & push | Done | Built `build/day7-rc2/SmartRetail-Setup-1.0.0-rc.2.exe` (`148,523,495` bytes, SHA-256 `628425cbf8c54032dae4f9d4e579c7386637dde69041ef823bdf396d10c0ef65`, RC.1 preserved); verified `v0.2.2 -> RC.2`, `RC.1 -> RC.2`, `tests/day7_desktop_acceptance.py`, offline DNS-blocked RC.2 workflow, and documentation updates. |

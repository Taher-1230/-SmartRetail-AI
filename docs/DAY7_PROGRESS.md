# SmartRetail Day 7 Release Verification Progress

**Branch:** `feature/day7-release`
**Starting Checkpoint:** `ff4a03eb73941d16679342513e95677a4aa109d9` (Day 6 baseline `70b28aea8d4dfad085c71a1cb7208c84d54d9af0`)
**Release Candidate:** `1.0.0-rc.1`

## Milestones

| Phase | Milestone | Status | Notes |
| --- | --- | --- | --- |
| Phase 1 | Inspect Codex Day 7 checkpoint, scripts, and baseline regressions | Done | Verified `ff4a03eb` clean tree; frontend lint/test (21)/build, desktop lint/test (16)/build passed; identified orphaned `PID 19244`/`24024` lock on `desktop/dist-installer/win-unpacked` and 2 test-only defects in `backend/tests/test_day7_acceptance.py`. |
| Phase 2 | Fix Day 7 acceptance test defects, run print/PDF smoke, live PG parity, and dependency audits | Done | Fixed `extraDiscountAmount` field and `sale_service.utc_now` monkeypatch in `backend/tests/test_day7_acceptance.py`. Full SQLite pytest **82 passed, 2 skipped**; live PG 17.12 vs SQLite parity **2 passed**; Electron 45.6.1 print/PDF smoke generated 6 valid PDFs (`invoice-58MM/80MM/A4`, `labels-40x25/50x25/A4`); `npm audit --omit=dev` (FE & desktop) 0 findings; `pip-audit -r backend/requirements-pack.txt` 0 findings. |
| Phase 3 | Package `SmartRetail-Setup-1.0.0-rc.1.exe` in isolated output dir (`build/day7-rc1`) | Pending | Uses `-OutputDirectory build\day7-rc1` to preserve existing installers (`0.2.1`, `0.2.2`, `0.3.0`) and avoid locked `desktop/dist-installer/win-unpacked`. |
| Phase 4 | Packaged desktop smoke, UI/workflow acceptance (`1366x768`), and 1k/5k/10k benchmarks | Pending | Covers `tests/packaged_desktop_smoke.py`, `tests/day7_desktop_acceptance.py`, and `tests/day7_benchmark.py`. |
| Phase 5 | Finalize `DAY7_TEST_REPORT.md`, `PERFORMANCE_REPORT.md`, final clean pass, and push `feature/day7-release` | Pending | Physical USB scanner, physical thermal printer, and operator sign-off remain Pending until shop verification. |

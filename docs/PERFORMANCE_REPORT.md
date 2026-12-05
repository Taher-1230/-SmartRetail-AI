# SmartRetail Day 7 Performance Report

Measured on 5 December 2026 against the packaged Windows x64 `1.0.0-rc.1` build (`build\day7-rc1\win-unpacked`, Electron `45.6.1`, Python `3.14.3` PyInstaller backend) using `tests/day7_benchmark.py`. Each tier used a disposable SQLite ledger seeded deterministically with `1,000`, `5,000`, and `10,000` products (`5x` sales, `6x` stock movements, `10x` journal entries, `15x` journal postings).

## Measured Benchmarks

| Metric | 1,000 Products | 5,000 Products | 10,000 Products |
| --- | ---: | ---: | ---: |
| Sales rows | 5,000 | 25,000 | 50,000 |
| Stock movements | 6,000 | 30,000 | 60,000 |
| Journal entries | 10,000 | 50,000 | 100,000 |
| Journal postings | 15,000 | 75,000 | 150,000 |
| SQLite database size (MiB) | 16.69 | 81.36 | 163.14 |
| Backend startup (`backend_startup_ms`) | 8,787.7 ms | 18,252.4 ms | 34,833.2 ms |
| Electron to login screen (`electron_to_login_ms`) | 8,921.3 ms | 17,522.4 ms | 22,428.0 ms |
| Graceful window close | 1,050 ms | 2,139 ms | 1,121 ms |
| Login API (`login_api_ms`) | 173.9 ms | 162.5 ms | 169.2 ms |
| Product search API (`search_api_ms`) | 40.6 ms | 66.9 ms | 77.8 ms |
| Barcode lookup API (`barcode_api_ms`) | 26.3 ms | 34.3 ms | 51.7 ms |
| Dashboard 4-request bundle (`dashboard_4_requests_ms`) | 221.6 ms | 577.6 ms | 1,042.6 ms |
| Full-year financial report, 361 days (`finance_361_days_ms`) | 773.5 ms | 4,061.8 ms | 8,077.6 ms |
| POS checkout API (`checkout_api_ms`) | 83.5 ms | 74.7 ms | 136.0 ms |
| Backup + verify (`backup_verify_ms`) | 1,510.0 ms | 7,200.4 ms | 14,536.3 ms |
| Restore + verify (`restore_verify_ms`) | 4,681.4 ms | 22,445.1 ms | 46,860.5 ms |
| Backend peak/working set (`backend_working_set_mib`) | 131.5 MiB | 136.2 MiB | 140.0 MiB |
| Electron main working set (`electron_main_working_set_mib`) | 124.8 MiB | 122.8 MiB | 123.8 MiB |

## Observations

- **Daily billing path stays responsive at 10k SKUs / 50k bills**: Barcode lookup (`51.7 ms`), product search (`77.8 ms`), login (`169.2 ms`), and transactional POS checkout (`136.0 ms`) remain fast under full 10,000-product / 150,000-posting scale, with flat process memory (`~140 MiB` backend, `~124 MiB` Electron main).
- **Startup, annual reports, and backup/restore scale with SQLite file size**: At `163.14 MiB` (10k tier), cold backend initialization (`34.8 s`) approaches the `40 s` environment-switch UI timeout (`SWITCH_TIMEOUT_MS`), 361-day financial report aggregation takes `8.08 s`, and full SHA-256 backup/restore verification takes `14.5 s` / `46.9 s`. Operators with large multi-year ledgers should allow up to one minute during cold launch or full restore verification.

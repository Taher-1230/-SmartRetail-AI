# Day 7 performance measurements

The Windows 11 24H2 test host has an Intel Core i5-7200U, four logical CPUs and 15.9 GiB RAM. Tests used the checksum-verified v0.3.0 package and the 1.0.0-rc.1 Windows x64 package with file-backed SQLite, separate scratch profiles and the normal database durability settings.

## Method

The [benchmark runner](../tests/day7_benchmark.py) generates one separate ledger per scale from application-created rows. It includes 101 synthetic buyers, 361 India business days of history, stock receipts and deductions, and both fully paid and partially paid sales. It verifies stock and journal row counts and independently checks expected revenue, COGS, receivables and matching journal debits and credits. The benchmark data is generated exclusively under a temporary root.

The per-operation values are the median of three local requests, except single-shot startup, backup and restore. Dashboard time is the elapsed sum of four sequential HTTP endpoints over the latest 91 business days. Finance covers 361 business days. Product search uses a selective catalogue query. Restore includes file verification, durable replacement and relogin requirement. Working set is an OS process measurement. Engine startup is time from process launch to verified health. The Electron option measures time to the rendered login form on an initialized ledger. Application and backend measurements are listed separately.

See the [Day 7 test report](DAY7_TEST_REPORT.md) for the package used. The measurements are observations from this host. Catalogue bootstrapping still reads the full inventory on sign-in.

## Measured results

Measurements for the verified package are recorded after running the benchmark.

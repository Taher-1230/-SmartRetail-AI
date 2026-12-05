"""Benchmark the Windows package against generated, disposable SQLite ledgers."""

import argparse
from contextlib import closing
import ctypes
from ctypes import wintypes
from datetime import datetime, timedelta
from decimal import Decimal
import json
from pathlib import Path
import sqlite3
from statistics import median
import tempfile
from time import perf_counter
from zoneinfo import ZoneInfo

from packaged_desktop_smoke import EMAIL, PASSWORD, packaged_backend, packaged_electron, wait_until


def row(db, table, condition="1", value=()):
    result = db.execute(f"SELECT * FROM {table} WHERE {condition} LIMIT 1", value).fetchone()
    assert result is not None, table
    return dict(result)


def insert_rows(db, table, rows):
    if rows:
        columns = list(rows[0])
        marks = ", ".join("?" for _ in columns)
        db.executemany(
            f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({marks})",
            (tuple(record[column] for column in columns) for record in rows),
        )


def fixture_id(group, number):
    return f"{group:02x}{number:030x}"


def seed(unpacked, data, product_count, sale_count, today):
    compiled = unpacked / "resources" / "backend" / "smartretail-backend.exe"
    with packaged_backend(compiled, data) as api:
        api.setup()
        category, _ = api.request("/api/categories", "POST", {"name": "Benchmark travel bags"}, expect=201)
        product, _ = api.request("/api/products", "POST", {
            "name": "Bench Travel Bag 00000", "sku": "BENCH-00000", "barcode": "BENCH-00000",
            "brand": "Benchmark", "categoryId": category["id"], "colour": "Navy", "size": "Cabin",
            "sellingPrice": "1500.00", "purchasePrice": "1000.00", "stockQuantity": 0, "reorderThreshold": 2,
        }, expect=201)
        api.request("/api/inventory/adjust", "POST", {
            "productId": product["id"], "quantityChange": 25, "reason": "Synthetic opening stock",
        }, expect=201)
        customer, _ = api.request("/api/customers", "POST", {
            "name": "Fixture customer", "phone": "9500000100", "creditPolicy": "UNLIMITED",
        }, expect=201)
        api.request("/api/sales", "POST", {
            "customerId": customer["id"], "paymentDueDate": (today + timedelta(days=30)).isoformat(),
            "payments": [{"method": "UPI", "amount": "500.00"}],
            "items": [{"productId": product["id"], "quantity": 1}],
        }, expect=201, key="benchmark-template")

    database = data / "data" / "smartretail.db"
    with closing(sqlite3.connect(f"{database.as_uri()}?mode=rw", uri=True)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        product = row(db, "products")
        customer = row(db, "customers")
        sale = row(db, "sales")
        item = row(db, "sale_items")
        outgoing = row(db, "stock_movements", "sale_id = ?", (sale["id"],))
        opening = row(db, "stock_movements", "sale_id IS NULL")
        payment = row(db, "payments")
        allocation = row(db, "payment_allocations")
        sale_entry = row(db, "journal_entries", "source_id = ?", (sale["id"],))
        payment_entry = row(db, "journal_entries", "id = ?", (payment["journal_entry_id"],))
        sale_postings = [dict(record) for record in db.execute(
            "SELECT * FROM journal_postings WHERE entry_id = ?", (sale_entry["id"],)
        )]
        payment_posting = row(db, "journal_postings", "entry_id = ?", (payment_entry["id"],))
        assert sale["total_amount"] == 150000 and payment_posting["amount"] == 50000

        catalog = [{**product, "id": fixture_id(1, number), "name": f"Bench Travel Bag {number:05d}",
                    "sku": f"BENCH-{number:05d}", "barcode": f"BENCH-{number:05d}", "stock_quantity": 25}
                   for number in range(1, product_count)]
        customers = [{**customer, "id": fixture_id(2, number), "reference": f"FIXTURE-{number:03d}",
                      "name": f"Fixture customer {number:03d}", "phone": str(9500000200 + number)}
                     for number in range(100)]
        insert_rows(db, "products", catalog)
        insert_rows(db, "customers", customers)
        insert_rows(db, "stock_movements", [
            {**opening, "id": fixture_id(3, index), "product_id": entry["id"],
             "created_at": f"{today - timedelta(days=361)} 06:00:00.000000"}
            for index, entry in enumerate(catalog)
        ])
        stock = [25] * len(catalog)
        credit_count = 1
        for start in range(1, sale_count, 1000):
            sales, items, movements, journal, postings, payments, allocations = [], [], [], [], [], [], []
            for number in range(start, min(start + 1000, sale_count)):
                index = number % len(catalog)
                entry = catalog[index]
                buyer = customers[number % len(customers)]
                day = today - timedelta(days=360 - (360 * number // sale_count))
                stamp = f"{day} 08:00:00.000000"
                due = (day + timedelta(days=30)).isoformat()
                sale_id = fixture_id(4, number)
                sale_entry_id = fixture_id(7, number)
                payment_entry_id = fixture_id(8, number)
                payment_id = fixture_id(9, number)
                credit = number % 5 == 0
                credit_count += int(credit)
                paid = 50000 if credit else 150000
                sales.append({**sale, "id": sale_id, "invoice_number": f"BENCH-INVOICE-{number:06d}",
                              "customer_id": buyer["id"], "customer_name": buyer["name"],
                              "customer_reference_snapshot": buyer["reference"], "customer_phone": buyer["phone"],
                              "payment_due_date": due if credit else None,
                              "payment_method": sale["payment_method"] if credit else "UPI",
                              "idempotency_key": None, "created_at": stamp})
                items.append({**item, "id": fixture_id(5, number), "sale_id": sale_id, "product_id": entry["id"],
                              "product_name_snapshot": entry["name"], "sku_snapshot": entry["sku"],
                              "barcode_snapshot": entry["barcode"]})
                movements.append({**outgoing, "id": fixture_id(6, number), "sale_id": sale_id,
                                  "product_id": entry["id"], "previous_quantity": stock[index],
                                  "new_quantity": stock[index] - 1, "created_at": stamp})
                stock[index] -= 1
                journal.append({**sale_entry, "id": sale_entry_id, "source_id": sale_id, "customer_id": buyer["id"],
                                "effective_date": day.isoformat(), "recorded_at": stamp})
                journal.append({**payment_entry, "id": payment_entry_id, "source_id": payment_id,
                                "customer_id": buyer["id"], "effective_date": day.isoformat(), "recorded_at": stamp})
                postings.extend({**posting, "entry_id": sale_entry_id} for posting in sale_postings)
                postings.append({**payment_posting, "entry_id": payment_entry_id, "amount": paid})
                payments.append({**payment, "id": payment_id, "reference": f"BENCH-PAYMENT-{number:06d}",
                                 "customer_id": buyer["id"], "amount": paid, "recorded_at": stamp,
                                 "journal_entry_id": payment_entry_id})
                allocations.append({**allocation, "id": fixture_id(10, number), "sale_id": sale_id,
                                    "payment_id": payment_id, "amount": paid})
            for table, rows in (("sales", sales), ("sale_items", items), ("stock_movements", movements),
                                ("journal_postings", postings), ("journal_entries", journal),
                                ("payments", payments), ("payment_allocations", allocations)):
                insert_rows(db, table, rows)
        db.executemany("UPDATE products SET stock_quantity = ? WHERE id = ?", zip(stock, (entry["id"] for entry in catalog)))
        assert db.execute("PRAGMA foreign_key_check").fetchone() is None
        counts = {table: db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                  for table in ("products", "sales", "stock_movements", "journal_entries", "journal_postings")}
        assert counts["products"] == product_count and counts["sales"] == sale_count
    return compiled, database, counts, credit_count


def working_set_mib(pid):
    class Counters(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("page_fault_count", wintypes.DWORD),
                    *((name, ctypes.c_size_t) for name in (
                        "peak_working_set", "working_set", "quota_peak_paged_pool", "quota_paged_pool",
                        "quota_peak_nonpaged_pool", "quota_nonpaged_pool", "pagefile", "peak_pagefile"))]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    handle = kernel32.OpenProcess(0x0410, False, pid)
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        counters = Counters()
        counters.cb = ctypes.sizeof(counters)
        read = kernel32.K32GetProcessMemoryInfo
        read.argtypes = (wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD)
        if not read(handle, ctypes.byref(counters), counters.cb):
            raise ctypes.WinError(ctypes.get_last_error())
        return round(counters.working_set / (1024 * 1024), 1)
    finally:
        kernel32.CloseHandle(handle)


def measure(action, samples=3):
    elapsed = []
    for _ in range(samples):
        started = perf_counter()
        action()
        elapsed.append((perf_counter() - started) * 1000)
    return round(median(elapsed), 1)


def run_tier(unpacked, root, product_count, sale_count, include_gui):
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    data = root / "data"
    compiled, database, counts, credit_count = seed(unpacked, data, product_count, sale_count, today)
    results = {"rows": counts, "database_mib": round(database.stat().st_size / (1024 * 1024), 2)}
    start = today - timedelta(days=360)
    oldest = today - timedelta(days=90)
    last_barcode = f"BENCH-{product_count - 1:05d}"
    with packaged_backend(compiled, data) as api:
        api.timeout = 240
        results["backend_startup_ms"] = round(api.startup_ms, 1)
        results["login_api_ms"] = measure(lambda: api.login(EMAIL, PASSWORD))

        def report():
            value, _ = api.request(f"/api/finance/report?start={start}&end={today}")
            assert Decimal(value["revenue"]) == sale_count * 1500
            assert Decimal(value["costOfGoodsSold"]) == sale_count * 1000
            assert Decimal(value["receivables"]) == credit_count * 1000
            assert value["journalDebits"] == value["journalCredits"]

        def dashboard():
            for endpoint in ("summary", "revenue", "categories", "top-products"):
                api.request(f"/api/dashboard/{endpoint}?startDate={oldest}&endDate={today}")

        results["search_api_ms"] = measure(lambda: api.request("/api/products?q=" + last_barcode))
        results["barcode_api_ms"] = measure(lambda: api.request("/api/products/barcode/" + last_barcode))
        results["dashboard_4_requests_ms"] = measure(dashboard)
        results["finance_361_days_ms"] = measure(report)
        results["backend_working_set_mib"] = working_set_mib(api.process.pid)
        product_id = api.request("/api/products/barcode/" + last_barcode)[0]["id"]
        results["checkout_api_ms"] = measure(lambda: api.request("/api/sales", "POST", {
            "paymentMethod": "UPI", "items": [{"productId": product_id, "quantity": 1}],
        }, expect=201))
        saved = []

        def backup():
            saved.append(api.request("/api/backups", "POST", {}, expect=201)[0]["filename"])

        results["backup_verify_ms"] = measure(backup, 1)
        results["restore_verify_ms"] = measure(lambda: api.request("/api/backups/restore", "POST", {
            "filePath": saved[0], "confirmationText": "RESTORE",
        }), 1)

    if include_gui:
        with packaged_electron(unpacked / "SmartRetail.exe", data, root / "profile") as browser:
            wait_until(lambda: browser.eval("Boolean(document.querySelector('input[type=password]'))"), "initial Login screen")
            results["electron_to_login_ms"] = round((perf_counter() - browser.started) * 1000, 1)
            results["electron_main_working_set_mib"] = working_set_mib(browser.process.pid)
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--unpacked", type=Path, required=True)
    parser.add_argument("--no-gui", action="store_true", help="Skip Electron startup measurements.")
    args = parser.parse_args()
    unpacked = args.unpacked.resolve(strict=True)
    for product_count in (1000, 5000, 10000):
        with tempfile.TemporaryDirectory(prefix="smartretail-benchmark-") as temporary:
            data = run_tier(unpacked, Path(temporary), product_count, product_count * 5, not args.no_gui)
            print(json.dumps(data), flush=True)


if __name__ == "__main__":
    main()

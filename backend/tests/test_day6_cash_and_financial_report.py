from datetime import timedelta
from decimal import Decimal
import sqlite3

import pytest

from app.services.sqlite_ledger import open_sqlite_file
from app.utils.business_time import business_date
from tests.test_restore_stabilization import HEADERS, _login, _restore_http, _snapshot, ledger_workspace

EXPECTED = {
    "revenue": "4500.00", "costOfGoodsSold": "3000.00", "grossProfit": "1500.00",
    "operatingExpenses": "300.00", "estimatedOperatingProfit": "1200.00",
    "receivables": "1000.00", "payables": "10000.00", "inventoryUnits": 17,
    "inventoryValuation": "17000.00", "expectedPhysicalCash": "6200.00",
}


def run_financial_acceptance(client, headers):
    def post(route, body, key=None, status=201):
        response = client.post(route, json=body, headers={**headers, "Idempotency-Key": key} if key else headers)
        assert response.status_code == status, (route, response.json())
        return response.json()

    updated = client.put("/api/finance/settings", headers=headers, json={"cashTrackingEnabled": True})
    assert updated.status_code == 200, updated.json()
    session = post("/api/cash-register/open", {"openingBalance": "5000.00"}, "accept-open")
    assert session["expectedCash"] == "5000.00"
    opening_report = client.get("/api/finance/report", headers=headers).json()
    assert Decimal(opening_report["revenue"]) == Decimal(opening_report["estimatedOperatingProfit"]) == 0
    assert Decimal(opening_report["journalDebits"]) == 0

    category = post("/api/categories", {"name": "Acceptance luggage"})
    product = post("/api/products", {
        "name": "Travelling Bag", "sku": "ACCEPT-001", "barcode": "ACCEPT001", "categoryId": category["id"],
        "purchasePrice": "1000.00", "sellingPrice": "1500.00", "stockQuantity": 0, "taxRate": 0,
        "brand": "Fixture", "colour": "Black", "size": "55cm", "reorderThreshold": 5,
    })
    supplier = post("/api/suppliers", {"name": "Acceptance supplier"})
    purchase = post("/api/purchases", {
        "supplierId": supplier["id"], "confirmImmediately": True, "purchaseDate": str(business_date()),
        "items": [{"productId": product["id"], "quantityReceived": 20, "unitPurchaseCost": "1000.00", "taxRate": 0}],
        "payments": [{"method": "BankTransfer", "amount": "8000.00"}],
    }, "accept-purchase")
    assert purchase["settlement"]["outstanding"] == "12000.00"
    buyer = post("/api/customers", {"name": "Acceptance buyer", "phone": "9999900120", "creditPolicy": "UNLIMITED"})
    sale = post("/api/sales", {
        "customerId": buyer["id"], "items": [{"productId": product["id"], "quantity": 3}],
        "payments": [{"method": "Cash", "amount": "2500.00"}],
    }, "accept-sale")
    assert sale["settlement"]["outstanding"] == "2000.00"
    customer_route = f"/api/customers/{buyer['id']}"
    collection = {"saleId": sale["id"], "tender": {"method": "Cash", "amount": "1000.00"}}
    collected = post(customer_route + "/collections", collection, "accept-collection")
    assert post(customer_route + "/collections", collection, "accept-collection")["id"] == collected["id"]

    expense_categories = client.get("/api/expense-categories", headers=headers).json()
    packaging = next(item for item in expense_categories if item["name"] == "Packaging")
    post("/api/expenses", {
        "categoryId": packaging["id"], "method": "Cash", "amount": "300.00",
        "effectiveDate": str(business_date()), "description": "Packing supplies",
    }, "accept-expense")
    supplier_route = f"/api/suppliers/{supplier['id']}"
    settlement = {
        "tender": {"method": "Cash", "amount": "2000.00"},
        "allocations": [{"purchaseId": purchase["id"], "amount": "2000.00"}],
    }
    paid = post(supplier_route + "/payments", settlement, "accept-payment")
    assert post(supplier_route + "/payments", settlement, "accept-payment")["id"] == paid["id"]
    report_response = client.get("/api/finance/report", headers=headers)
    assert report_response.status_code == 200, report_response.json()
    report = report_response.json()
    for field, expected in EXPECTED.items():
        assert Decimal(report[field]) == Decimal(expected), (field, report[field], expected)
    assert Decimal(report["journalDebits"]) == Decimal(report["journalCredits"])
    assert report["unreconciledPurchases"] == 0
    tender_rows = {item["method"]: item for item in report["tenders"]}
    assert Decimal(tender_rows["Cash"]["received"]) == 3500
    assert Decimal(tender_rows["Cash"]["paid"]) == 2300
    assert Decimal(tender_rows["BankTransfer"]["paid"]) == 8000
    statement = client.get(customer_route + "/statement", headers=headers).json()
    assert Decimal(statement["outstanding"]) == 1000
    assert len(statement["invoices"]) == 1 and len(statement["payments"]) == 2
    suppliers = client.get(supplier_route + "/statement", headers=headers).json()
    assert Decimal(suppliers["outstanding"]) == 10000
    assert len(suppliers["purchases"]) == 1 and len(suppliers["payments"]) == 2

    closing = {"sessionId": session["id"], "actualCash": "6150.00", "note": "Recorded variance"}
    closed = post("/api/cash-register/close", closing, "accept-close", 200)
    assert Decimal(closed["expectedCash"]) == 6200
    assert Decimal(closed["variance"]) == -50
    assert post("/api/cash-register/close", closing, "accept-close", 200)["id"] == session["id"]
    post("/api/cash-register/close", closing, "duplicate-close", 409)
    return tuple(Decimal(report[field]) for field in EXPECTED)


def test_mandatory_day6_acceptance_on_file_sqlite_with_backup_restore(ledger_workspace):
    client, paths = ledger_workspace
    assert run_financial_acceptance(client, HEADERS) == tuple(Decimal(value) for value in EXPECTED.values())
    snapshot = _snapshot(client)
    post_restore = _restore_http(client, snapshot)
    assert post_restore.status_code == 200, post_restore.json()
    counts = post_restore.json()["recordCounts"]
    assert counts["cash_sessions"] == counts["expenses"] == counts["purchases"] == counts["sales"] == 1
    assert counts["payments"] == counts["payment_allocations"] == 4
    assert counts["journal_entries"] == 7
    client.cookies.clear()
    _login(client)
    history = client.get("/api/cash-register", headers=HEADERS).json()["history"]
    assert Decimal(history[0]["expectedCash"]) == 6200
    with open_sqlite_file(paths.db_file, mode="rw") as db:
        with pytest.raises(sqlite3.IntegrityError, match="Only an open cash session"):
            db.execute("UPDATE cash_sessions SET opening_balance=1")


def test_disabled_tracking_reversal_and_closed_register_corrections(ledger_workspace):
    client, _paths = ledger_workspace

    def post(route, payload, key, status=201):
        response = client.post(route, headers={**HEADERS, "Idempotency-Key": key}, json=payload)
        assert response.status_code == status, response.json()
        return response.json()

    initial = client.get("/api/finance/report", headers=HEADERS).json()
    assert initial["cashTrackingEnabled"] is False and initial["expectedPhysicalCash"] is None
    assert client.put("/api/finance/settings", headers=HEADERS, json={"cashTrackingEnabled": True}).status_code == 200
    categories = client.get("/api/expense-categories", headers=HEADERS).json()
    expense = {
        "categoryId": categories[0]["id"], "effectiveDate": str(business_date() - timedelta(days=1)),
        "description": "Synthetic electricity invoice", "method": "Cash", "amount": "400",
    }
    assert post("/api/expenses", expense, "expense-before-open", 409)["code"] == "REGISTER_NOT_OPEN"
    session = post("/api/cash-register/open", {"openingBalance": "3000"}, "open")
    post("/api/cash-register/open", {"openingBalance": "3000"}, "same-register", 409)
    saved = post("/api/expenses", expense, "expense")
    reversal = post(f"/api/expenses/{saved['id']}/reversals", {"reason": "Correct duplicate bill"}, "reverse")
    assert reversal["reversesId"] == saved["id"]
    post(f"/api/expenses/{saved['id']}/reversals", {"reason": "Correct duplicate bill"}, "duplicate-reversal", 409)
    post("/api/cash-register/movements", {"kind": "OWNER_CONTRIBUTION", "amount": "100", "note": "Owner float"}, "owner")
    closed = post("/api/cash-register/close", {"sessionId": session["id"], "actualCash": "3100"}, "close", 200)
    assert Decimal(closed["expectedCash"]) == 3100
    post("/api/cash-register/open", {"openingBalance": "1000"}, "second-open")
    adjustment = post("/api/cash-register/movements", {
        "kind": "CORRECTION_OUT", "amount": "50", "note": "Till correction", "adjustsSessionId": session["id"],
    }, "correction")
    assert adjustment["adjustsSessionId"] == session["id"]
    registers = client.get("/api/cash-register", headers=HEADERS).json()
    assert Decimal(registers["active"]["expectedCash"]) == 950
    assert Decimal(registers["history"][0]["expectedCash"]) == 3100

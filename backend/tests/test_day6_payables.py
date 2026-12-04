from concurrent.futures import ThreadPoolExecutor

from app.services.sqlite_ledger import open_sqlite_file
from app.utils.business_time import business_date
from tests.test_day6_finance_foundation import _create_v022_copy
from tests.test_day6_receivables import _catalog, _post
from tests.test_restore_stabilization import HEADERS, _login, _restore_http, _snapshot, ledger_workspace


def _purchase_inputs(client):
    product = _catalog(client)
    supplier = _post(client, "/api/suppliers", {"name": "Supplier payment fixture"})
    payload = {
        "supplierId": supplier["id"], "supplierInvoiceNumber": "SUP-2026-100",
        "confirmImmediately": True, "purchaseDate": str(business_date()),
        "items": [{"productId": product["id"], "quantityReceived": 20, "unitPurchaseCost": "1000.00"}],
    }
    return supplier, payload


def test_purchase_and_supplier_settlements_share_one_inventory_receipt(ledger_workspace):
    client, paths = ledger_workspace
    supplier, payload = _purchase_inputs(client)
    _post(client, "/api/purchases", {
        **payload, "payments": [{"method": "BankTransfer", "amount": "20000.01"}],
    }, "reject-overpay", expected=409)
    with open_sqlite_file(paths.db_file) as db:
        assert db.execute("SELECT stock_quantity FROM products").fetchone() == (10,)
        assert db.execute("SELECT count(*) FROM purchases").fetchone() == (0,)

    payload["payments"] = [{"method": "BankTransfer", "amount": "8000.00"}]
    purchase = _post(client, "/api/purchases", payload, "purchase")
    assert purchase["settlement"]["outstanding"] == "12000.00"
    assert _post(client, "/api/purchases", payload, "purchase")["id"] == purchase["id"]
    route = f"/api/suppliers/{supplier['id']}"
    payment = {
        "tender": {"method": "Cash", "amount": "7000.00"},
        "allocations": [{"purchaseId": purchase["id"], "amount": "7000.00"}],
    }

    def attempt(index):
        return client.post(route + "/payments", headers={**HEADERS, "Idempotency-Key": f"pay-{index}"}, json=payment)

    with ThreadPoolExecutor(max_workers=2) as executor:
        responses = list(executor.map(attempt, range(2)))
    assert sorted(response.status_code for response in responses) == [201, 409]
    winner = next(index for index, response in enumerate(responses) if response.status_code == 201)
    assert attempt(winner).json()["id"] == responses[winner].json()["id"]
    statement = client.get(route + "/statement", headers=HEADERS).json()
    assert statement["outstanding"] == "5000.00"
    assert len(statement["payments"]) == 2
    assert any(payment["allocations"][0]["purchaseId"] == purchase["id"] for payment in statement["payments"])
    with open_sqlite_file(paths.db_file) as db:
        assert db.execute("SELECT stock_quantity FROM products").fetchone() == (30,)
        assert db.execute("SELECT count(*) FROM stock_movements WHERE movement_type='PURCHASE'").fetchone() == (1,)
        assert db.execute("SELECT count(*) FROM journal_entries WHERE event_type='PURCHASE_CONFIRMED'").fetchone() == (1,)


def test_legacy_purchase_is_unknown_until_verified_and_collectable_without_new_stock(ledger_workspace):
    client, paths = ledger_workspace
    supplier, payload = _purchase_inputs(client)
    purchase = _post(client, "/api/purchases", payload)
    old = paths.backups / "supplier-022.db"
    _create_v022_copy(_snapshot(client), old)
    assert _restore_http(client, old).status_code == 200
    client.cookies.clear()
    _login(client)
    route = f"/api/suppliers/{supplier['id']}"
    unknown = client.get(route + "/statement", headers=HEADERS).json()
    assert unknown["unreconciled"] == 1
    assert unknown["purchases"][0]["settlement"]["status"] == "UNKNOWN"
    payment = {
        "tender": {"method": "UPI", "amount": "1000"},
        "allocations": [{"purchaseId": purchase["id"], "amount": "1000"}],
    }
    assert _post(client, route + "/payments", payment, "unknown", expected=409)["code"] == "PAYABLE_UNKNOWN"
    _post(client, "/api/finance/reconciliation", {
        "purchaseId": purchase["id"], "status": "PARTIAL", "outstanding": "2000",
        "effectiveDate": str(business_date()), "sourceReference": "Supplier confirmation",
        "reason": "Verified from historical source",
    }, "reconciled")
    _post(client, route + "/payments", payment, "pay-reconciled")
    statement = client.get(route + "/statement", headers=HEADERS).json()
    assert statement["purchases"][0]["settlement"]["historicalStatus"] == "PARTIAL"
    assert statement["outstanding"] == "1000.00"
    assert len(statement["payments"]) == 1
    with open_sqlite_file(paths.db_file) as db:
        assert db.execute("SELECT stock_quantity FROM products").fetchone() == (30,)
        assert db.execute("SELECT count(*) FROM journal_entries WHERE event_type='PURCHASE_CONFIRMED'").fetchone() == (0,)

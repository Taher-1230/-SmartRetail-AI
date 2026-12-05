from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal

from app.services.sqlite_ledger import open_sqlite_file
from app.utils.business_time import business_date
from tests.test_day6_finance_foundation import _add_customer
from tests.test_day6_receivables import _catalog, _post
from tests.test_restore_stabilization import HEADERS, _login, _restore_http, _snapshot, ledger_workspace


def _quote(client, customer, product, quantity, key):
    return _post(client, "/api/orders", {
        "customerId": customer["id"], "validThrough": str(business_date() + timedelta(days=14)),
        "deliveryDate": str(business_date() + timedelta(days=7)), "notes": "Synthetic wedding order",
        "items": [{"productId": product["id"], "quantity": quantity}],
    }, key)


def test_quote_can_exceed_stock_but_reservations_and_pos_cannot(ledger_workspace):
    client, paths = ledger_workspace
    product = _catalog(client)
    customer = _add_customer(client, "Wedding customer", "9999900100")
    overstock = _quote(client, customer, product, 12, "overstock-quote")
    assert overstock["items"][0]["physicalStock"] == overstock["items"][0]["availableToSell"] == 10
    assert overstock["status"] == "DRAFT"
    route = f"/api/orders/{overstock['id']}"
    _post(client, route + "/confirm", {}, "overstock-confirm", expected=409)
    drafts = [_quote(client, customer, product, 7, f"quote-{index}") for index in range(2)]

    def confirm(index):
        return client.post(f"/api/orders/{drafts[index]['id']}/confirm", headers={
            **HEADERS, "Idempotency-Key": f"confirm-{index}",
        })

    with ThreadPoolExecutor(max_workers=2) as pool:
        attempts = list(pool.map(confirm, range(2)))
    assert sorted(response.status_code for response in attempts) == [200, 409]
    winner = next(response.json() for response in attempts if response.status_code == 200)
    assert winner["items"][0]["physicalStock"] == 10
    assert winner["items"][0]["availableToSell"] == 3
    assert client.get("/api/products", headers=HEADERS).json()["items"][0]["availableToSell"] == 3
    inventory = client.get("/api/inventory", headers=HEADERS).json()
    assert inventory["items"][0]["stockQuantity"] == 10
    assert inventory["items"][0]["availableToSell"] == 3

    sale = {"paymentMethod": "UPI", "items": [{"productId": product["id"], "quantity": 4}]}
    assert _post(client, "/api/sales", sale, "reserved-sale", expected=409)["code"] == "INSUFFICIENT_STOCK"
    stock = _post(client, "/api/inventory/adjust", {
        "productId": product["id"], "quantityChange": -4, "reason": "Verify reservations",
    }, expected=409)
    assert stock["code"] == "RESERVED_STOCK"
    assert client.patch(f"/api/products/{product['id']}", headers=HEADERS, json={"isActive": False}).status_code == 409
    with open_sqlite_file(paths.db_file) as db:
        assert db.execute("SELECT stock_quantity FROM products").fetchone() == (10,)


def test_advance_is_a_liability_then_applied_once_at_original_price(ledger_workspace):
    client, paths = ledger_workspace
    product = _catalog(client)
    customer = _add_customer(client, "Original Wedding Name", "9999900101")
    order = _quote(client, customer, product, 2, "conversion-quote")
    route = f"/api/orders/{order['id']}"
    confirmed = _post(client, route + "/confirm", {}, "confirmed", expected=200)
    assert confirmed["orderReference"].startswith("ORD-")
    advance = {"tender": {"method": "UPI", "amount": "1000.00"}}
    assert Decimal(_post(client, route + "/advances", advance, "advance")["advanceBalance"]) == 1000
    assert Decimal(_post(client, route + "/advances", advance, "advance")["advanceBalance"]) == 1000
    report = client.get("/api/finance/report", headers=HEADERS).json()
    assert Decimal(report["customerAdvances"]) == 1000
    assert Decimal(report["revenue"]) == 0
    assert client.patch(f"/api/products/{product['id']}", headers=HEADERS, json={"sellingPrice": "1550"}).status_code == 200
    assert client.put(f"/api/customers/{customer['id']}", headers=HEADERS, json={
        "name": "Updated Customer Name", "phone": customer["phone"], "creditPolicy": "DISABLED",
    }).status_code == 200
    _post(client, route + "/ready", {}, "ready", expected=200)
    invoice_input = {"payments": [{"method": "Card", "amount": "2000.00"}]}
    invoice = _post(client, route + "/invoice", invoice_input, "convert")
    assert invoice["customerName"] == "Original Wedding Name"
    assert invoice["items"][0]["priceSourceSnapshot"] == "AGREED"
    assert invoice["totalAmount"] == 3000
    assert Decimal(invoice["advanceApplied"]) == 1000
    assert Decimal(invoice["settlement"]["received"]) == 3000
    assert invoice["settlement"]["outstanding"] == "0.00"
    assert _post(client, route + "/invoice", invoice_input, "convert")["id"] == invoice["id"]
    _post(client, route + "/invoice", invoice_input, "new-conversion-key", expected=409)
    report = client.get("/api/finance/report", headers=HEADERS).json()
    assert Decimal(report["customerAdvances"]) == 0
    assert Decimal(report["revenue"]) == 3000
    with open_sqlite_file(paths.db_file) as db:
        assert db.execute("SELECT stock_quantity FROM products").fetchone() == (8,)
        assert db.execute("SELECT COUNT(*) FROM journal_entries WHERE event_type='ORDER_ADVANCE_APPLIED'").fetchone() == (1,)
    restored = _restore_http(client, _snapshot(client))
    assert restored.status_code == 200, restored.json()
    counts = restored.json()["recordCounts"]
    assert counts["retail_orders"] == counts["order_items"] == counts["order_tenders"] == 1
    client.cookies.clear()
    _login(client)
    result = client.get(route, headers=HEADERS).json()
    assert result["status"] == "COMPLETED" and result["completedSaleId"] == invoice["id"]


def test_cancel_refunds_the_advance_once_and_releases_reservations(ledger_workspace):
    client, paths = ledger_workspace
    product = _catalog(client)
    customer = _add_customer(client, "Cancelled customer", "9999900102")
    order = _quote(client, customer, product, 5, "cancellation-quote")
    route = f"/api/orders/{order['id']}"
    _post(client, route + "/confirm", {}, "confirm", expected=200)
    _post(client, route + "/advances", {"tender": {"method": "BankTransfer", "amount": "2500"}}, "paid")
    _post(client, route + "/cancel", {"reason": "Customer cancellation"}, "missing-refund", expected=422)
    body = {"reason": "Customer cancellation", "refundMethod": "BankTransfer"}
    cancelled = _post(client, route + "/cancel", body, "cancelled", expected=200)
    assert cancelled["status"] == "CANCELLED"
    assert cancelled["items"][0]["availableToSell"] == 10
    assert Decimal(cancelled["advanceBalance"]) == 0
    paid_back = [row for row in cancelled["payments"] if row["direction"] == "OUT"]
    assert len(paid_back) == 1 and Decimal(paid_back[0]["amount"]) == 2500
    assert _post(client, route + "/cancel", body, "cancelled", expected=200)["payments"] == cancelled["payments"]
    _post(client, route + "/cancel", body, "duplicate-refund", expected=409)
    with open_sqlite_file(paths.db_file) as db:
        assert db.execute("SELECT stock_quantity FROM products").fetchone() == (10,)
        assert db.execute("SELECT count(*) FROM sales").fetchone() == (0,)

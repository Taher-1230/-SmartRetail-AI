from concurrent.futures import ThreadPoolExecutor

from app.services import journal_service
from app.services.sqlite_ledger import open_sqlite_file
from app.utils.business_time import business_date
from app.utils.errors import ApiError
from tests.test_day6_finance_foundation import _add_customer
from tests.test_restore_stabilization import HEADERS, ledger_workspace


def _post(client, route, body, key=None, expected=201):
    headers = HEADERS if key is None else {**HEADERS, "Idempotency-Key": key}
    response = client.post(route, headers=headers, json=body)
    assert response.status_code == expected, response.json()
    return response.json()


def _catalog(client):
    category = _post(client, "/api/categories", {"name": "Receivables fixture"})
    return _post(client, "/api/products", {
        "name": "Overnight bag", "sku": "REC-BAG", "barcode": "RECBAG",
        "categoryId": category["id"], "purchasePrice": "1000.00",
        "sellingPrice": "1500.00", "stockQuantity": 10, "brand": "Fixture",
        "colour": "Black", "size": "Medium", "reorderThreshold": 1,
    })


def test_split_credit_collection_and_refund_never_double_post(ledger_workspace):
    client, paths = ledger_workspace
    product = _catalog(client)
    customer = _add_customer(client, "Credit Customer", "9999900003", creditPolicy="FIXED_LIMIT", creditLimit="2500")
    customer_route = f"/api/customers/{customer['id']}"
    body = {
        "customerId": customer["id"], "paymentDueDate": str(business_date()),
        "payments": [{"method": "Cash", "amount": "2200.00", "cashTendered": "2500"}, {"method": "UPI", "amount": "300.00"}],
        "items": [{"productId": product["id"], "quantity": 3}],
    }
    invoice = _post(client, "/api/sales", body, "split-sale")
    assert invoice["paymentMethod"] == "Split"
    assert invoice["settlement"]["outstanding"] == "2000.00"
    assert _post(client, "/api/sales", body, "split-sale")["id"] == invoice["id"]
    _post(client, "/api/sales", {**body, "paymentDueDate": None}, "split-sale", expected=409)

    amount = {"saleId": invoice["id"], "tender": {"method": "Cash", "amount": "1200.00"}}

    def collect(index):
        return client.post(customer_route + "/collections", json=amount, headers={
            **HEADERS, "Idempotency-Key": f"collect-{index}",
        })

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(collect, range(2)))
    assert sorted(result.status_code for result in results) == [201, 409]
    winner = next(index for index, result in enumerate(results) if result.status_code == 201)
    assert collect(winner).json()["id"] == results[winner].json()["id"]

    returned = _post(client, "/api/returns", {
        "saleId": invoice["id"], "items": [{"saleItemId": invoice["items"][0]["id"], "quantity": 1}],
        "reason": "Verified return fixture", "refundPayments": [],
    }, "return-credit")
    assert returned["receivableReduction"] == "800.00"
    assert returned["refundOutstanding"] == "700.00"
    refund_route = f"/api/returns/{returned['id']}/refunds"
    refund = {"tender": {"method": "BankTransfer", "amount": "700.00"}, "note": "Verified refund"}
    first = _post(client, refund_route, refund, "refund-recorded")
    assert _post(client, refund_route, refund, "refund-recorded")["id"] == first["id"]
    _post(client, refund_route, refund, "different-key", expected=409)
    statement = client.get(customer_route + "/statement", headers=HEADERS).json()
    assert statement["outstanding"] == "0.00"
    assert statement["salesTotal"] == "4500.00"
    assert statement["returnsTotal"] == "1500.00"
    assert len(statement["payments"]) == 4
    with open_sqlite_file(paths.db_file) as db:
        assert db.execute("SELECT COUNT(*) FROM sales").fetchone() == (1,)
        assert db.execute("SELECT stock_quantity FROM products").fetchone() == (8,)
        assert db.execute("SELECT COUNT(*) FROM payments").fetchone() == (4,)
        assert db.execute(
            "SELECT SUM(CASE WHEN credit_account='REVENUE' THEN amount ELSE -amount END) "
            "FROM journal_postings WHERE 'REVENUE' IN (debit_account,credit_account)"
        ).fetchone() == (300000,)


def test_credit_policy_is_checked_with_lock_and_overrides_are_audited(ledger_workspace):
    client, paths = ledger_workspace
    product = _catalog(client)
    customer = _add_customer(client, "Credit policies", "9999900003", creditPolicy="FIXED_LIMIT", creditLimit="1000")
    sale_payload = {
        "customerId": customer["id"], "payments": [{"method": "UPI", "amount": "700.00"}],
        "items": [{"productId": product["id"], "quantity": 1}],
    }

    def attempt(index):
        return client.post("/api/sales", headers={**HEADERS, "Idempotency-Key": f"limit-{index}"}, json=sale_payload)

    with ThreadPoolExecutor(max_workers=2) as executor:
        responses = list(executor.map(attempt, range(2)))
    assert sorted(response.status_code for response in responses) == [201, 409]
    assert any(response.json().get("code") == "CREDIT_APPROVAL_REQUIRED" for response in responses)
    second = _post(client, "/api/sales", {**sale_payload, "creditOverrideReason": "Verified exception"}, "credit-approval")
    assert second["settlement"]["outstanding"] == "800.00"
    anonymous = _post(client, "/api/sales", {**sale_payload, "customerId": None}, "walk-in-credit", expected=422)
    assert anonymous["code"] == "CUSTOMER_REQUIRED"
    with open_sqlite_file(paths.db_file) as db:
        assert db.execute("SELECT count(*) FROM sales WHERE credit_approved_by_id IS NOT NULL").fetchone() == (1,)
        assert db.execute("SELECT count(*) FROM journal_entries WHERE note='Verified exception'").fetchone() == (1,)
        assert db.execute("SELECT stock_quantity FROM products").fetchone() == (8,)


def test_sale_operational_records_and_postings_roll_back_together(ledger_workspace, monkeypatch):
    client, paths = ledger_workspace
    product = _catalog(client)
    record = journal_service.record_payment

    def fail_card(db, **kwargs):
        if kwargs["tender"].method == "Card":
            raise ApiError(409, "Injected payment recording failure.", "TEST_FAILURE")
        return record(db, **kwargs)

    monkeypatch.setattr(journal_service, "record_payment", fail_card)
    _post(client, "/api/sales", {
        "payments": [{"method": "Cash", "amount": "1000"}, {"method": "Card", "amount": "500"}],
        "items": [{"productId": product["id"], "quantity": 1}],
    }, "reject-atomically", expected=409)
    with open_sqlite_file(paths.db_file) as db:
        for table in ("sales", "journal_entries", "journal_postings", "payments", "payment_allocations", "financial_requests"):
            assert db.execute(f"SELECT count(*) FROM {table}").fetchone() == (0,)
        assert db.execute("SELECT stock_quantity FROM products").fetchone() == (10,)


def test_cogs_uses_four_decimal_wac_and_partial_returns_allocate_rounded_paise(ledger_workspace):
    client, paths = ledger_workspace
    product = _catalog(client)
    with open_sqlite_file(paths.db_file, mode="rw") as db:
        db.execute("UPDATE products SET purchase_price_exact = 10000049")
        db.commit()
    invoice = _post(client, "/api/sales", {
        "paymentMethod": "UPI", "items": [{"productId": product["id"], "quantity": 2}],
    }, "rounded-cost")
    assert invoice["grossProfit"] == 999.99
    for index in range(2):
        _post(client, "/api/returns", {
            "saleId": invoice["id"], "refundMethod": "UPI", "reason": "Separate returned unit",
            "items": [{"saleItemId": invoice["items"][0]["id"], "quantity": 1}],
        }, f"rounded-return-{index}")
    with open_sqlite_file(paths.db_file) as db:
        costs = sorted(row[0] for row in db.execute(
            "SELECT amount FROM journal_postings WHERE debit_account='INVENTORY' AND credit_account='COGS'"
        ))
        assert costs == [100000, 100001]
        assert db.execute("SELECT unit_purchase_cost_exact, cost_total_snapshot FROM sale_items").fetchone() == (10000049, 200001)
        assert db.execute("SELECT stock_quantity, purchase_price_exact FROM products").fetchone() == (10, 10000049)

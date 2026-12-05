from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from app.services import sale_service
from app.services.sqlite_ledger import open_sqlite_file
from app.utils.business_time import business_date
from tests.test_restore_stabilization import HEADERS, ledger_workspace


def test_acceptance_stock_cash_and_ledger_agree(ledger_workspace):
    client, paths = ledger_workspace
    today = business_date()

    def post(path, json, key=None, status=201):
        headers = {**HEADERS, "Idempotency-Key": key} if key else HEADERS
        result = client.post(path, json=json, headers=headers)
        assert result.status_code == status, (path, result.json())
        return result.json()

    def get(path):
        result = client.get(path, headers=HEADERS)
        assert result.status_code == 200, (path, result.json())
        return result.json()

    assert client.put("/api/finance/settings", headers=HEADERS, json={"cashTrackingEnabled": True}).status_code == 200
    register = post("/api/cash-register/open", {"openingBalance": "5000"}, "acceptance-open")
    category = post("/api/categories", {"name": "Day 7 fictional catalogue"})
    bags, handbags, favours = [
        post("/api/products", {
            "name": name, "sku": f"D7-{code}", "barcode": f"D7-{code}", "categoryId": category["id"],
            "sellingPrice": price, "purchasePrice": cost, "taxRate": "0", "stockQuantity": 0,
            "brand": "Fixture", "colour": "Navy", "size": "Medium", "reorderThreshold": 2,
        }) for name, code, price, cost in (
            ("Cabin travel bag", "CABIN", "1500", "1000"),
            ("Paise test handbag", "HANDBAG", "599.99", "300"),
            ("Wedding favour pouch", "POUCH", "250.50", "100"),
        )
    ]
    supplier = post("/api/suppliers", {"name": "Day 7 fictional supplier"})
    receipt = post("/api/purchases", {
        "supplierId": supplier["id"], "purchaseDate": str(today), "confirmImmediately": True,
        "items": [{"productId": product["id"], "quantityReceived": quantity, "unitPurchaseCost": cost}
                  for product, quantity, cost in ((bags, 20, "1000"), (handbags, 10, "300"), (favours, 20, "100"))],
        "payments": [{"method": "BankTransfer", "amount": "8000"}],
    }, "acceptance-purchase")
    assert receipt["settlement"]["outstanding"] == "17000.00"
    retail = post("/api/customers", {"name": "Fixture retail", "phone": "9500000120", "creditPolicy": "UNLIMITED"})
    wholesale = post("/api/customers", {"name": "Fixture wholesale", "phone": "9500000121", "customerType": "WHOLESALE"})
    price = client.put(f"/api/products/{favours['id']}/pricing", headers=HEADERS, json={
        "wholesalePrice": "200", "wholesaleMinQuantity": 4,
        "tiers": [{"minimumQuantity": 6, "unitPrice": "180"}],
    })
    assert price.status_code == 200, price.json()

    cash = post("/api/sales", {
        "paymentMethod": "Cash", "cashReceived": "2000",
        "items": [{"productId": bags["id"], "quantity": 1}],
    }, "cash-bag")
    assert cash["totalAmount"] == 1500 and cash["changeReturned"] == 500
    upi = post("/api/sales", {
        "paymentMethod": "UPI", "extraDiscountAmount": "20",
        "items": [{"productId": handbags["id"], "quantity": 1}],
    }, "discount-upi")
    assert Decimal(str(upi["totalAmount"])) == Decimal("579.99")
    split = post("/api/sales", {
        "customerId": retail["id"], "paymentDueDate": str(today + timedelta(days=7)),
        "payments": [{"method": "Cash", "amount": "1000"}, {"method": "UPI", "amount": "500"}],
        "items": [{"productId": bags["id"], "quantity": 2}],
    }, "split-udhaar")
    assert split["settlement"]["outstanding"] == "1500.00"
    collection = {"saleId": split["id"], "tender": {"method": "Cash", "amount": "500"}}
    collect_path = f"/api/customers/{retail['id']}/collections"
    assert post(collect_path, collection, "acceptance-collection") == post(collect_path, collection, "acceptance-collection")
    returned = post("/api/returns", {
        "saleId": cash["id"], "reason": "Resellable acceptance return",
        "items": [{"saleItemId": cash["items"][0]["id"], "quantity": 1, "condition": "RESELLABLE"}],
        "refundPayments": [{"method": "Cash", "amount": "1500"}],
    }, "acceptance-return")
    assert Decimal(returned["refundOutstanding"]) == 0
    wholesale_sale = post("/api/sales", {
        "customerId": wholesale["id"], "paymentMethod": "UPI",
        "items": [{"productId": favours["id"], "quantity": 6}],
    }, "quantity-tier")
    assert Decimal(str(wholesale_sale["totalAmount"])) == 1080

    def quote(quantity, key):
        order = post("/api/orders", {
            "customerId": retail["id"], "validThrough": str(today + timedelta(days=7)),
            "deliveryDate": str(today + timedelta(days=4)),
            "items": [{"productId": favours["id"], "quantity": quantity}],
        }, key)
        path = f"/api/orders/{order['id']}"
        confirmed = post(path + "/confirm", {}, f"{key}-confirm", 200)
        line = confirmed["items"][0]
        assert (line["physicalStock"], line["availableToSell"]) == (14, 14 - quantity)
        return path

    cancelled = quote(4, "cancelled")
    post(cancelled + "/advances", {"tender": {"method": "Cash", "amount": "300"}}, "cash-advance")
    cancel = {"refundMethod": "Cash", "reason": "Synthetic cancellation and refund"}
    cancelled_result = post(cancelled + "/cancel", cancel, "cancelled-refund", 200)
    assert cancelled_result["items"][0]["availableToSell"] == 14
    assert post(cancelled + "/cancel", cancel, "cancelled-refund", 200)["payments"] == cancelled_result["payments"]
    completed = quote(3, "completed")
    post(completed + "/advances", {"tender": {"method": "UPI", "amount": "200"}}, "upi-advance")
    post(completed + "/ready", {}, "order-ready", 200)
    invoice = {"payments": [{"method": "Cash", "amount": "551.50"}]}
    final_sale = post(completed + "/invoice", invoice, "acceptance-final")
    assert Decimal(str(final_sale["totalAmount"])) == Decimal("751.50")
    assert Decimal(final_sale["advanceApplied"]) == 200
    assert post(completed + "/invoice", invoice, "acceptance-final")["id"] == final_sale["id"]

    supplier_path = f"/api/suppliers/{supplier['id']}"
    post(supplier_path + "/payments", {
        "tender": {"method": "Cash", "amount": "2000"},
        "allocations": [{"purchaseId": receipt["id"], "amount": "2000"}],
    }, "supplier-cash")
    packaging = next(row for row in get("/api/expense-categories") if row["name"] == "Packaging")
    post("/api/expenses", {
        "categoryId": packaging["id"], "method": "Cash", "amount": "300",
        "effectiveDate": str(today), "description": "Synthetic packaging expense",
    }, "expense-cash")
    report = get("/api/finance/report")
    expected = {
        "revenue": "5411.49", "costOfGoodsSold": "3200", "grossProfit": "2211.49",
        "operatingExpenses": "300", "estimatedOperatingProfit": "1911.49",
        "receivables": "1000", "payables": "15000", "refundPayable": "0", "customerAdvances": "0",
        "inventoryValuation": "21800", "inventoryUnits": "38", "expectedPhysicalCash": "4751.50",
    }
    for field, value in expected.items():
        assert Decimal(report[field]) == Decimal(value), field
    assert report["receivableAging"] == {"Current": "1000.00"}
    assert report["payableAging"] == {"No due date": "15000.00"}
    assert report["journalDebits"] == report["journalCredits"]
    by_method = {row["method"]: (Decimal(row["received"]), Decimal(row["paid"])) for row in report["tenders"]}
    assert by_method["Cash"] == (Decimal("3851.50"), Decimal("4100"))
    assert by_method["UPI"] == (Decimal("2359.99"), Decimal("0"))
    assert by_method["BankTransfer"] == (Decimal("0"), Decimal("8000"))
    closed = post("/api/cash-register/close", {
        "sessionId": register["id"], "actualCash": "4701.50", "note": "Fictional cash variance",
    }, "acceptance-close", 200)
    assert closed["variance"] == "-50.00"
    with open_sqlite_file(paths.db_file) as db:
        assert dict(db.execute("SELECT sku, stock_quantity FROM products")) == {"D7-CABIN": 18, "D7-HANDBAG": 9, "D7-POUCH": 11}
        assert db.execute("SELECT COUNT(*) FROM sales").fetchone() == (5,)
        assert db.execute("SELECT COUNT(*) FROM sales_returns").fetchone() == (1,)
        assert db.execute("SELECT COUNT(*) FROM payment_allocations").fetchone() == (10,)
        assert db.execute("PRAGMA foreign_key_check").fetchone() is None


def test_dashboard_uses_shop_day_boundaries(ledger_workspace, monkeypatch):
    client, _paths = ledger_workspace
    category = client.post("/api/categories", headers=HEADERS, json={"name": "Boundary fixture"}).json()
    product = client.post("/api/products", headers=HEADERS, json={
        "name": "Boundary bag", "sku": "BOUNDARY", "barcode": "BOUNDARY", "categoryId": category["id"],
        "brand": "Fixture", "colour": "Navy", "size": "Small",
        "sellingPrice": "30.25", "purchasePrice": "15", "stockQuantity": 4, "reorderThreshold": 1,
    }).json()
    stamps = (
        datetime(2025, 3, 3, 18, 29, 59, 999999, tzinfo=timezone.utc),
        datetime(2025, 3, 3, 18, 30, 0, 0, tzinfo=timezone.utc),
        datetime(2025, 3, 4, 18, 29, 59, 999999, tzinfo=timezone.utc),
    )
    for ordinal, stamp in enumerate(stamps):
        monkeypatch.setattr(sale_service, "utc_now", lambda value=stamp: value)
        sale = client.post("/api/sales", headers={**HEADERS, "Idempotency-Key": f"shop-day-{ordinal}"}, json={
            "paymentMethod": "UPI", "items": [{"productId": product["id"], "quantity": 1}],
        })
        assert sale.status_code == 201, sale.json()
    params = {"startDate": date(2025, 3, 4), "endDate": date(2025, 3, 4)}
    summary = client.get("/api/dashboard/summary", headers=HEADERS, params=params).json()
    trend = client.get("/api/dashboard/revenue", headers=HEADERS, params=params).json()
    assert Decimal(str(summary["totalRevenue"])) == Decimal("60.50")
    assert len(trend) == 1 and trend[0]["dateKey"] == "2025-03-04"
    assert Decimal(str(trend[0]["revenue"])) == Decimal("60.50")
    invalid = client.get("/api/dashboard/summary?startDate=not-a-date", headers=HEADERS)
    assert invalid.status_code == 422 and invalid.json()["code"] == "INVALID_DATE_RANGE"

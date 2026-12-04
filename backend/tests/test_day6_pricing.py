from decimal import Decimal

from app.services.sqlite_ledger import open_sqlite_file
from tests.test_day6_finance_foundation import _add_customer
from tests.test_day6_receivables import _catalog, _post
from tests.test_restore_stabilization import HEADERS, _login, ledger_workspace


def test_wholesale_precedence_mrp_and_snapshot(ledger_workspace):
    client, paths = ledger_workspace
    product = _catalog(client)
    customer = _add_customer(client, "Wholesale buyer", "9999900001", customerType="WHOLESALE")
    route = f"/api/products/{product['id']}/pricing"
    config = {
        "mrp": "1600", "wholesalePrice": "1300", "wholesaleMinQuantity": 2,
        "tiers": [{"minimumQuantity": 3, "unitPrice": "1200"}, {"minimumQuantity": 5, "unitPrice": "1100"}],
    }
    assert client.put(route, headers=HEADERS, json=config).status_code == 200

    def bill(quantity, **options):
        return {
            "paymentMethod": "UPI", "customerId": customer["id"],
            "items": [{"productId": product["id"], "quantity": quantity, **options}],
        }

    for quantity, amount, source in [(1, 1500, "RETAIL"), (2, 2600, "WHOLESALE"), (4, 4800, "TIER"), (5, 5500, "TIER")]:
        price = _post(client, "/api/sales/pricing-preview", bill(quantity), expected=200)
        assert Decimal(price["totalAmount"]) == amount
        assert price["lines"][0]["source"] == source
    _post(client, "/api/sales", {**bill(5), "expectedTotal": "5500.01"}, "stale-price", expected=409)
    saved = _post(client, "/api/sales", {**bill(5), "expectedTotal": "5500"}, "wholesale-price")
    assert saved["items"][0]["unitPrice"] == 1100
    assert saved["items"][0]["priceSourceSnapshot"] == "TIER"
    assert client.put(route, headers=HEADERS, json={**config, "tiers": []}).status_code == 200
    invoice = client.get(f"/api/sales/{saved['id']}", headers=HEADERS).json()
    assert invoice["items"][0]["unitPrice"] == 1100
    _post(client, "/api/sales", {**bill(1, unitPriceOverride="1700"), "pricingApprovalReason": "Attempt above MRP"}, "mrp", expected=422)
    _post(client, "/api/sales", {**bill(1), "extraDiscountAmount": "600"}, "loss", expected=409)
    approved = _post(client, "/api/sales", {**bill(1, unitPriceOverride="900"), "pricingApprovalReason": "Approved display clearance"}, "clearance")
    assert approved["items"][0]["priceSourceSnapshot"] == "OVERRIDE"
    with open_sqlite_file(paths.db_file) as db:
        assert db.execute("SELECT pricing_approval_reason FROM sales WHERE invoice_number=?", (approved["invoiceNumber"],)).fetchone() == ("Approved display clearance",)
        assert db.execute("SELECT mrp, wholesale_price FROM products").fetchone() == (160000, 130000)


def test_employee_cannot_change_prices_and_discount_limit_is_server_enforced(ledger_workspace):
    client, _paths = ledger_workspace
    product = _catalog(client)
    _post(client, "/api/users", {
        "name": "Cashier", "email": "checkout@smartretail.example", "password": "SyntheticDiscount!2026", "role": "employee",
    })
    assert client.put("/api/finance/settings", headers=HEADERS, json={"employeeDiscountLimitPercent": "10"}).status_code == 200
    client.cookies.clear()
    _login(client, "checkout@smartretail.example", "SyntheticDiscount!2026")
    assert client.put(f"/api/products/{product['id']}/pricing", headers=HEADERS, json={"mrp": "2000"}).status_code == 403
    item = {"productId": product["id"], "quantity": 1}
    denied = _post(client, "/api/sales", {
        "paymentMethod": "UPI", "items": [{**item, "unitPriceOverride": "1450"}], "pricingApprovalReason": "Invalid employee approval",
    }, "employee-override", expected=403)
    assert denied["code"] == "PRICE_OVERRIDE_FORBIDDEN"
    denied = _post(client, "/api/sales", {
        "paymentMethod": "UPI", "items": [item], "extraDiscountAmount": "151",
    }, "employee-discount", expected=403)
    assert denied["code"] == "DISCOUNT_LIMIT"

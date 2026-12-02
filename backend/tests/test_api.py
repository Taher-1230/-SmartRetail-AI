import uuid
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.product import Product
from app.models.sale import Sale
from app.models.stock_movement import StockMovement


def _login(client: TestClient, email: str, password: str) -> None:
    res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text


def _create_sample_product(
    client: TestClient,
    category_id: str,
    *,
    name: str = "Skyline Cabin Trolley",
    sku: str = "SR-TB-101",
    barcode: str = "8901425101012",
    purchase_price: str = "2000.00",
    selling_price: str = "3000.00",
    stock_quantity: int = 10,
    reorder_threshold: int = 5,
) -> dict:
    res = client.post(
        "/api/products",
        json={
            "name": name,
            "sku": sku,
            "barcode": barcode,
            "categoryId": category_id,
            "brand": "Skybags",
            "colour": "Navy",
            "size": "55 cm",
            "purchasePrice": purchase_price,
            "sellingPrice": selling_price,
            "stockQuantity": stock_quantity,
            "reorderThreshold": reorder_threshold,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


def test_health_endpoint(client: TestClient) -> None:
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] in {"ok", "degraded"}


def test_auth_login_me_logout_and_unauthorized_access(
    client: TestClient,
    seeded_users_and_categories: dict,
) -> None:
    # Unauthenticated request rejected
    unauth = client.get("/api/products")
    assert unauth.status_code == 401
    assert unauth.json()["code"] == "UNAUTHORIZED"

    # Bad password rejected
    bad_login = client.post(
        "/api/auth/login",
        json={"email": "admin@smartretail.example", "password": "WrongPassword!"},
    )
    assert bad_login.status_code == 401

    # Valid login sets HttpOnly cookie and populates /api/auth/me
    _login(client, "admin@smartretail.example", "AdminPass123!")
    me_res = client.get("/api/auth/me")
    assert me_res.status_code == 200
    assert me_res.json()["email"] == "admin@smartretail.example"
    assert me_res.json()["role"] == "admin"

    # Logout clears cookie
    logout_res = client.post("/api/auth/logout")
    assert logout_res.status_code == 204
    assert client.get("/api/auth/me").status_code == 401

    # Repeated login -> me -> logout cycle works cleanly without stale state
    _login(client, "admin@smartretail.example", "AdminPass123!")
    assert client.get("/api/auth/me").status_code == 200
    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/auth/me").status_code == 401

    _login(client, "cashier@smartretail.example", "CashierPass123!")
    me_cashier = client.get("/api/auth/me")
    assert me_cashier.status_code == 200
    assert me_cashier.json()["role"] == "employee"
    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/auth/me").status_code == 401


def test_role_permissions_admin_vs_employee(
    client: TestClient,
    seeded_users_and_categories: dict,
) -> None:
    cat_bags = seeded_users_and_categories["cat_bags"]

    # Admin creates product and employee account
    _login(client, "admin@smartretail.example", "AdminPass123!")
    product = _create_sample_product(client, str(cat_bags.id))

    user_res = client.post(
        "/api/users",
        json={
            "name": "New Cashier",
            "email": "newcashier@smartretail.example",
            "password": "Password123!",
            "role": "employee",
        },
    )
    assert user_res.status_code == 201

    # Switch to employee session
    _login(client, "cashier@smartretail.example", "CashierPass123!")

    # Employee cannot list/create users, create products, edit prices, or deactivate products
    assert client.get("/api/users").status_code == 403
    assert (
        client.post(
            "/api/users",
            json={
                "name": "Unauthorized",
                "email": "unauth@smartretail.example",
                "password": "Password123!",
                "role": "employee",
            },
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/products",
            json={
                "name": "Blocked SKU",
                "sku": "SR-EMP-001",
                "barcode": "8901425999888",
                "categoryId": str(cat_bags.id),
                "brand": "Brand",
                "colour": "Black",
                "size": "M",
                "purchasePrice": "500.00",
                "sellingPrice": "800.00",
                "stockQuantity": 5,
                "reorderThreshold": 2,
            },
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/products/{product['id']}",
            json={"sellingPrice": "3500.00"},
        ).status_code
        == 403
    )
    assert client.delete(f"/api/products/{product['id']}").status_code == 403

    # Employee CAN view products, adjust stock, and update non-pricing attributes
    assert client.get("/api/products").status_code == 200
    assert (
        client.patch(
            f"/api/products/{product['id']}",
            json={"colour": "Charcoal"},
        ).status_code
        == 200
    )


def test_product_crud_validation_duplicate_sku_barcode_and_soft_delete(
    client: TestClient,
    seeded_users_and_categories: dict,
) -> None:
    cat_bags = seeded_users_and_categories["cat_bags"]
    _login(client, "admin@smartretail.example", "AdminPass123!")

    prod = _create_sample_product(client, str(cat_bags.id))

    # Lookup by barcode
    barcode_res = client.get(f"/api/products/barcode/{prod['barcode']}")
    assert barcode_res.status_code == 200
    assert barcode_res.json()["id"] == prod["id"]

    # Duplicate SKU rejected
    dup_sku = client.post(
        "/api/products",
        json={
            "name": "Another Bag",
            "sku": "sr-tb-101",
            "barcode": "8901425777001",
            "categoryId": str(cat_bags.id),
            "brand": "Skybags",
            "colour": "Red",
            "size": "M",
            "purchasePrice": "1000.00",
            "sellingPrice": "1500.00",
            "stockQuantity": 5,
            "reorderThreshold": 2,
        },
    )
    assert dup_sku.status_code == 409
    assert dup_sku.json()["code"] == "DUPLICATE_SKU"

    # Duplicate barcode rejected
    dup_barcode = client.post(
        "/api/products",
        json={
            "name": "Another Bag 2",
            "sku": "SR-TB-999",
            "barcode": prod["barcode"],
            "categoryId": str(cat_bags.id),
            "brand": "Skybags",
            "colour": "Red",
            "size": "M",
            "purchasePrice": "1000.00",
            "sellingPrice": "1500.00",
            "stockQuantity": 5,
            "reorderThreshold": 2,
        },
    )
    assert dup_barcode.status_code == 409
    assert dup_barcode.json()["code"] == "DUPLICATE_BARCODE"

    # Invalid sellingPrice < purchasePrice rejected
    bad_price = client.post(
        "/api/products",
        json={
            "name": "Bad Price Bag",
            "sku": "SR-BAD-001",
            "barcode": "8901425777002",
            "categoryId": str(cat_bags.id),
            "brand": "Skybags",
            "colour": "Red",
            "size": "M",
            "purchasePrice": "1500.00",
            "sellingPrice": "1000.00",
            "stockQuantity": 5,
            "reorderThreshold": 2,
        },
    )
    assert bad_price.status_code == 422

    # Invalid negative stock rejected
    bad_stock = client.post(
        "/api/products",
        json={
            "name": "Bad Stock Bag",
            "sku": "SR-BAD-002",
            "barcode": "8901425777003",
            "categoryId": str(cat_bags.id),
            "brand": "Skybags",
            "colour": "Red",
            "size": "M",
            "purchasePrice": "500.00",
            "sellingPrice": "900.00",
            "stockQuantity": -4,
            "reorderThreshold": 2,
        },
    )
    assert bad_stock.status_code == 422

    # Soft delete removes from active list while preserving record
    del_res = client.delete(f"/api/products/{prod['id']}")
    assert del_res.status_code == 204
    active_list = client.get("/api/products").json()
    assert active_list["total"] == 0
    full_list = client.get("/api/products?includeInactive=true").json()
    assert full_list["total"] == 1
    assert full_list["items"][0]["isActive"] is False


def test_negative_stock_prevention_on_inventory_adjust(
    client: TestClient,
    seeded_users_and_categories: dict,
) -> None:
    cat_bags = seeded_users_and_categories["cat_bags"]
    _login(client, "admin@smartretail.example", "AdminPass123!")
    prod = _create_sample_product(client, str(cat_bags.id), stock_quantity=5)

    # Attempt to deduct more than available
    over_deduct = client.post(
        "/api/inventory/adjust",
        json={
            "productId": prod["id"],
            "quantityChange": -6,
            "reason": "Damaged units write-off",
        },
    )
    assert over_deduct.status_code == 409
    assert over_deduct.json()["code"] == "NEGATIVE_STOCK"

    # Valid addition updates stock and records movement
    valid_add = client.post(
        "/api/inventory/adjust",
        json={
            "productId": prod["id"],
            "quantityChange": 7,
            "reason": "Supplier delivery received",
        },
    )
    assert valid_add.status_code == 201
    assert valid_add.json()["product"]["stockQuantity"] == 12

    movements = client.get("/api/inventory/movements").json()
    assert len(movements) == 1
    assert movements[0]["quantityChange"] == 7


def test_atomic_checkout_rollback_idempotency_historical_snapshots_and_dashboard(
    client: TestClient,
    db_session: Session,
    seeded_users_and_categories: dict,
) -> None:
    cat_bags = seeded_users_and_categories["cat_bags"]
    cat_decor = seeded_users_and_categories["cat_decor"]

    _login(client, "admin@smartretail.example", "AdminPass123!")
    assert (
        client.put(
            "/api/store-settings",
            json={
                "storeName": "Janta Creation",
                "isGstRegistered": True,
                "gstin": "27AABCU9603R1ZM",
                "invoicePrefix": "INV",
                "taxPricingMode": "EXCLUSIVE",
                "defaultTaxRate": "12.00",
            },
        ).status_code
        == 200
    )
    prod_a = _create_sample_product(
        client,
        str(cat_bags.id),
        name="Cabin Trolley",
        sku="SR-TB-201",
        barcode="8901425201011",
        purchase_price="2000.00",
        selling_price="3000.00",
        stock_quantity=10,
        reorder_threshold=4,
    )
    client.patch(f"/api/products/{prod_a['id']}", json={"taxRate": "12.00"})
    prod_b = _create_sample_product(
        client,
        str(cat_decor.id),
        name="Brass Urli",
        sku="SR-DP-202",
        barcode="8901425202025",
        purchase_price="500.00",
        selling_price="900.00",
        stock_quantity=2,
        reorder_threshold=3,
    )
    client.patch(f"/api/products/{prod_b['id']}", json={"taxRate": "12.00"})
    inactive_prod = _create_sample_product(
        client,
        str(cat_decor.id),
        name="Discontinued Diya",
        sku="SR-DP-203",
        barcode="8901425203039",
        purchase_price="100.00",
        selling_price="200.00",
        stock_quantity=5,
        reorder_threshold=2,
    )
    client.delete(f"/api/products/{inactive_prod['id']}")

    # 1. Inactive product rejected
    inactive_res = client.post(
        "/api/sales",
        json={
            "paymentMethod": "Cash",
            "items": [{"productId": inactive_prod["id"], "quantity": 1, "discountPercent": 0}],
        },
    )
    assert inactive_res.status_code == 400
    assert inactive_res.json()["code"] == "INACTIVE_PRODUCT"

    # 2. Insufficient stock on second item rolls back first item too
    rollback_res = client.post(
        "/api/sales",
        json={
            "paymentMethod": "UPI",
            "items": [
                {"productId": prod_a["id"], "quantity": 3, "discountPercent": 0},
                {"productId": prod_b["id"], "quantity": 5, "discountPercent": 0},  # only 2 left
            ],
        },
    )
    assert rollback_res.status_code == 409
    assert rollback_res.json()["code"] == "INSUFFICIENT_STOCK"

    # Confirm prod_a stock was NOT deducted and zero sales/movements persisted
    db_session.expire_all()
    prod_a_db = db_session.get(Product, uuid.UUID(prod_a["id"]))
    assert prod_a_db is not None and prod_a_db.stock_quantity == 10
    assert db_session.query(Sale).count() == 0
    assert db_session.query(StockMovement).count() == 0

    # 3. Successful checkout computes server-side prices + GST + gross profit
    # prod_a: 2 * 3000 = 6000 (10% disc = 600 -> 5400), cost = 4000
    # prod_b: 1 * 900 = 900 (0% disc -> 900), cost = 500
    # extra discount = 100 -> subtotal 6900, discount_total 700, net_before_tax = 6200
    # GST 12% of 6200 = 744.00, total_amount = 6944.00
    # gross_profit = 6200 - 4500 = 1700.00
    sale_payload = {
        "customerName": "Aarav Mehta",
        "paymentMethod": "UPI",
        "extraDiscountAmount": "100.00",
        "items": [
            {"productId": prod_a["id"], "quantity": 2, "discountPercent": "10"},
            {"productId": prod_b["id"], "quantity": 1, "discountPercent": "0"},
        ],
    }
    idem_headers = {"Idempotency-Key": "pos-checkout-idem-001"}
    sale_res = client.post("/api/sales", json=sale_payload, headers=idem_headers)
    assert sale_res.status_code == 201, sale_res.text
    sale_data = sale_res.json()

    assert Decimal(str(sale_data["subtotal"])) == Decimal("6900.0")
    assert Decimal(str(sale_data["discountTotal"])) == Decimal("700.0")
    assert Decimal(str(sale_data["taxAmount"])) == Decimal("744.0")
    assert Decimal(str(sale_data["totalAmount"])) == Decimal("6944.0")
    assert Decimal(str(sale_data["grossProfit"])) == Decimal("1700.0")

    # Verify inventory deducted: prod_a 10->8, prod_b 2->1
    assert client.get(f"/api/products/{prod_a['id']}").json()["stockQuantity"] == 8
    assert client.get(f"/api/products/{prod_b['id']}").json()["stockQuantity"] == 1

    # 4. Duplicate checkout with same Idempotency-Key returns same sale & does NOT deduct again
    dup_sale_res = client.post("/api/sales", json=sale_payload, headers=idem_headers)
    assert dup_sale_res.status_code == 201
    assert dup_sale_res.json()["id"] == sale_data["id"]
    assert client.get(f"/api/products/{prod_a['id']}").json()["stockQuantity"] == 8

    # 5. Historical price snapshot preservation after admin edits product price
    price_update = client.patch(
        f"/api/products/{prod_a['id']}",
        json={"purchasePrice": "2500.00", "sellingPrice": "4500.00"},
    )
    assert price_update.status_code == 200

    fetched_sale = client.get(f"/api/sales/{sale_data['id']}").json()
    sold_item_a = next(i for i in fetched_sale["items"] if i["productId"] == prod_a["id"])
    assert Decimal(str(sold_item_a["unitPrice"])) == Decimal("3000.0")
    assert Decimal(str(sold_item_a["unitCost"])) == Decimal("2000.0")
    assert Decimal(str(fetched_sale["grossProfit"])) == Decimal("1700.0")

    # 6. Dashboard calculations reflect actual DB records (revenue kept separate from tax collected)
    summary = client.get("/api/dashboard/summary?range=30d").json()
    assert summary["totalTransactions"] == 1
    assert Decimal(str(summary["totalRevenue"])) == Decimal("6200.0")
    assert Decimal(str(summary["taxCollected"])) == Decimal("744.0")
    assert Decimal(str(summary["grossProfit"])) == Decimal("1700.0")
    assert summary["lowStockCount"] == 1  # prod_b has 1 <= threshold 3

    cats = client.get("/api/dashboard/categories?range=30d").json()
    assert len(cats) == 2

    top = client.get("/api/dashboard/top-products?range=30d&limit=5").json()
    assert top[0]["sku"] == "SR-TB-201"

    rev_series = client.get("/api/dashboard/revenue?range=7d").json()
    assert len(rev_series) == 7

    inv_overview = client.get("/api/inventory").json()
    assert inv_overview["summary"]["lowStockCount"] == 1
    assert len(client.get("/api/inventory/low-stock").json()) == 1

    # Excessive discount rejected with 400
    excess_disc = client.post(
        "/api/sales",
        json={
            "paymentMethod": "Cash",
            "extraDiscountAmount": "99999.00",
            "items": [{"productId": prod_a["id"], "quantity": 1, "discountPercent": "0"}],
        },
    )
    assert excess_disc.status_code == 400
    assert excess_disc.json()["code"] == "EXCESSIVE_DISCOUNT"

    # Sales search & payment filter
    filtered_sales = client.get("/api/sales?q=Aarav&paymentMethod=UPI").json()
    assert filtered_sales["total"] == 1

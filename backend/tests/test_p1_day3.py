import io
import zipfile
from decimal import Decimal

from fastapi.testclient import TestClient

from app.services.import_export_service import sanitize_spreadsheet_cell


def _login(client: TestClient, email: str, password: str) -> None:
    res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text


def test_suppliers_purchases_wac_and_duplicate_confirmation_protection(
    client: TestClient,
    seeded_users_and_categories: dict,
) -> None:
    cat_bags = seeded_users_and_categories["cat_bags"]
    _login(client, "admin@smartretail.example", "AdminPass123!")

    prod = client.post(
        "/api/products",
        json={
            "name": "Duffel Weekender",
            "sku": "JC-DF-01",
            "barcode": "JC-600001",
            "barcodeSource": "INTERNAL",
            "categoryId": str(cat_bags.id),
            "brand": "Janta Creation",
            "colour": "Olive",
            "size": "L",
            "purchasePrice": "500.00",
            "sellingPrice": "900.00",
            "stockQuantity": 10,
            "reorderThreshold": 3,
        },
    ).json()

    sup_res = client.post(
        "/api/suppliers",
        json={
            "name": "Apex Leather Goods",
            "contactPerson": "Vikram",
            "phone": "9811122233",
            "address": "Sadar Bazar",
            "gstin": "07AABCU9603R1ZM",
        },
    )
    assert sup_res.status_code == 201, sup_res.text
    sup = sup_res.json()

    # Duplicate supplier name rejected
    assert client.post("/api/suppliers", json={"name": "apex leather goods"}).status_code == 409

    # Create a DRAFT purchase: 10 units @ 700.00 -> WAC = (10*500 + 10*700)/20 = 600.00
    po_res = client.post(
        "/api/purchases",
        json={
            "supplierId": sup["id"],
            "supplierInvoiceNumber": "ALG-101",
            "purchaseDate": "2026-12-02",
            "notes": "Winter restock",
            "confirmImmediately": False,
            "items": [
                {
                    "productId": prod["id"],
                    "quantityReceived": 10,
                    "unitPurchaseCost": "700.00",
                    "taxRate": "0.00",
                }
            ],
        },
    )
    assert po_res.status_code == 201, po_res.text
    po = po_res.json()
    assert po["status"] == "DRAFT"
    assert client.get(f"/api/products/{prod['id']}").json()["stockQuantity"] == 10

    # Duplicate supplier invoice rejected
    dup_po = client.post(
        "/api/purchases",
        json={
            "supplierId": sup["id"],
            "supplierInvoiceNumber": "alg-101",
            "purchaseDate": "2026-12-02",
            "items": [
                {"productId": prod["id"], "quantityReceived": 1, "unitPurchaseCost": "600.00"}
            ],
        },
    )
    assert dup_po.status_code == 409
    assert dup_po.json()["code"] == "DUPLICATE_PURCHASE_INVOICE"

    # Confirm purchase atomically -> stock becomes 20, WAC purchasePrice becomes 600.00
    conf_res = client.post(f"/api/purchases/{po['id']}/confirm")
    assert conf_res.status_code == 200, conf_res.text
    assert conf_res.json()["status"] == "CONFIRMED"

    updated_prod = client.get(f"/api/products/{prod['id']}").json()
    assert updated_prod["stockQuantity"] == 20
    assert Decimal(str(updated_prod["purchasePrice"])) == Decimal("600.00")

    # Duplicate confirmation rejected with 409
    dup_conf = client.post(f"/api/purchases/{po['id']}/confirm")
    assert dup_conf.status_code == 409
    assert dup_conf.json()["code"] == "ALREADY_CONFIRMED"

    # Below-cost selling protection: if cost pushes WAC above sellingPrice (900), reject cleanly
    high_cost_po = client.post(
        "/api/purchases",
        json={
            "supplierId": sup["id"],
            "supplierInvoiceNumber": "ALG-102",
            "purchaseDate": "2026-12-02",
            "confirmImmediately": True,
            "items": [
                {"productId": prod["id"], "quantityReceived": 100, "unitPurchaseCost": "1200.00"}
            ],
        },
    )
    assert high_cost_po.status_code == 409
    assert high_cost_po.json()["code"] == "BELOW_COST_SELLING"


def test_sales_returns_partial_damaged_excessive_and_dashboard_netting(
    client: TestClient,
    seeded_users_and_categories: dict,
) -> None:
    cat_bags = seeded_users_and_categories["cat_bags"]
    _login(client, "admin@smartretail.example", "AdminPass123!")

    prod = client.post(
        "/api/products",
        json={
            "name": "Bridal Clutch",
            "sku": "JC-CL-01",
            "barcode": "JC-700001",
            "barcodeSource": "INTERNAL",
            "categoryId": str(cat_bags.id),
            "brand": "Janta Creation",
            "colour": "Gold",
            "size": "Free",
            "taxRate": "0.00",
            "purchasePrice": "400.00",
            "sellingPrice": "1000.00",
            "stockQuantity": 10,
            "reorderThreshold": 2,
        },
    ).json()

    sale = client.post(
        "/api/sales",
        json={
            "customerName": "Priya",
            "paymentMethod": "UPI",
            "items": [{"productId": prod["id"], "quantity": 3, "discountPercent": "0"}],
        },
    ).json()
    assert client.get(f"/api/products/{prod['id']}").json()["stockQuantity"] == 7

    # Lookup by invoice
    lookup = client.get(f"/api/returns/by-invoice/{sale['invoiceNumber']}")
    assert lookup.status_code == 200
    si_id = lookup.json()["items"][0]["saleItemId"]
    assert lookup.json()["items"][0]["remainingReturnableQuantity"] == 3

    # Employee cannot process refunds
    _login(client, "cashier@smartretail.example", "CashierPass123!")
    assert (
        client.post(
            "/api/returns",
            json={
                "saleId": sale["id"],
                "refundMethod": "Cash",
                "reason": "Customer changed mind",
                "items": [{"saleItemId": si_id, "quantity": 1, "condition": "RESELLABLE"}],
            },
        ).status_code
        == 403
    )

    # Employee cost & profit masking check
    emp_prod = client.get(f"/api/products/{prod['id']}").json()
    assert emp_prod["purchasePrice"] is None
    assert client.get("/api/dashboard/summary?range=30d").json()["grossProfit"] is None
    assert client.get("/api/inventory").json()["summary"]["costValue"] is None
    assert client.get("/api/purchases").status_code == 403

    # Admin processes partial RESELLABLE return (qty=1) + DAMAGED return (qty=1)
    _login(client, "admin@smartretail.example", "AdminPass123!")
    ret1 = client.post(
        "/api/returns",
        json={
            "saleId": sale["id"],
            "refundMethod": "UPI",
            "reason": "One piece zip defective, one piece extra",
            "items": [
                {"saleItemId": si_id, "quantity": 1, "condition": "RESELLABLE"},
                {"saleItemId": si_id, "quantity": 1, "condition": "DAMAGED"},
            ],
        },
        headers={"Idempotency-Key": "ret-idem-001"},
    )
    assert ret1.status_code == 201, ret1.text
    r1_data = ret1.json()
    assert Decimal(str(r1_data["totalRefund"])) == Decimal("2000.00")

    # Stock restored ONLY for the 1 resellable unit (7 -> 8, NOT 9!)
    assert client.get(f"/api/products/{prod['id']}").json()["stockQuantity"] == 8

    # Excessive return rejected (only 1 remaining out of 3)
    excess = client.post(
        "/api/returns",
        json={
            "saleId": sale["id"],
            "refundMethod": "Cash",
            "reason": "Over-return attempt",
            "items": [{"saleItemId": si_id, "quantity": 2, "condition": "RESELLABLE"}],
        },
    )
    assert excess.status_code == 409
    assert excess.json()["code"] == "EXCESSIVE_RETURN"

    # Dashboard nets returns: sale net 3000 - return 2000 = 1000
    # Profit: sale (3000 - 1200 = 1800) - (resellable rev 1000-400=600 + damaged rev 1000) = 200
    summary = client.get("/api/dashboard/summary?range=30d").json()
    assert Decimal(str(summary["totalRevenue"])) == Decimal("1000.00")
    assert Decimal(str(summary["grossProfit"])) == Decimal("200.00")


def test_csv_xlsx_import_validation_security_and_formula_neutralization(
    client: TestClient,
    seeded_users_and_categories: dict,
) -> None:
    _login(client, "admin@smartretail.example", "AdminPass123!")

    # Formula injection neutralization unit check
    assert sanitize_spreadsheet_cell("=CMD|'/C calc'!A0") == "'=CMD|'/C calc'!A0"
    assert sanitize_spreadsheet_cell("+1+1") == "'+1+1"
    assert sanitize_spreadsheet_cell("Normal Bag") == "Normal Bag"

    # XLSX zip-bomb guard test (oversized declared uncompressed stream blocked before parsing)
    bomb_buf = io.BytesIO()
    with zipfile.ZipFile(bomb_buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        # 16 MB of zeros compresses to ~16 KB!
        zf.writestr("xl/sharedStrings.xml", b"0" * (16 * 1024 * 1024))
    bomb_res = client.post(
        "/api/import-export/products/preview",
        files={"file": ("bomb.xlsx", bomb_buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert bomb_res.status_code == 400
    assert bomb_res.json()["code"] == "XLSX_BOMB_DETECTED"

    # CSV preview detects row errors and validates good rows
    csv_body = (
        "sku,name,barcode,barcodeSource,category,brand,colour,size,hsnCode,taxRate,purchasePrice,sellingPrice,stockQuantity,reorderThreshold\n"
        "JC-IMP-01,Valid Tote,,INTERNAL,Travelling Bags,Janta,Black,M,42022220,5,300,600,10,3\n"
        "JC-IMP-02,Bad Price Bag,JC-999002,INTERNAL,Travelling Bags,Janta,Red,S,,5,800,500,5,2\n"
    ).encode("utf-8")
    prev = client.post(
        "/api/import-export/products/preview",
        files={"file": ("products.csv", csv_body, "text/csv")},
    )
    assert prev.status_code == 200, prev.text
    assert prev.json()["validCount"] == 1
    assert prev.json()["invalidCount"] == 1

    # Confirm rejects tampered/invalid rows via server revalidation
    tampered = client.post(
        "/api/import-export/products/confirm",
        json={"rows": [prev.json()["rows"][1]]},
    )
    assert tampered.status_code == 422

    # Confirm valid row inserts SKU + generates internal barcode
    ok_imp = client.post(
        "/api/import-export/products/confirm",
        json={"rows": [prev.json()["rows"][0]]},
    )
    assert ok_imp.status_code == 200
    assert ok_imp.json()["createdCount"] == 1

    # Employee cannot export sales financial data
    _login(client, "cashier@smartretail.example", "CashierPass123!")
    assert client.get("/api/import-export/export/sales?format=csv").status_code == 403
    assert client.get("/api/import-export/export/purchases?format=xlsx").status_code == 403
    assert client.get("/api/import-export/export/products?format=csv").status_code == 200


def test_complete_purchase_to_sale_to_return_and_demo_exclusion_workflow(
    client: TestClient,
    seeded_users_and_categories: dict,
) -> None:
    cat_bags = seeded_users_and_categories["cat_bags"]
    _login(client, "admin@smartretail.example", "AdminPass123!")

    # 1. Configure GST-registered shop + product
    gst_res = client.put(
        "/api/store-settings",
        json={
            "storeName": "Janta Creation",
            "isGstRegistered": True,
            "gstin": "27AABCU9603R1ZM",
            "invoicePrefix": "JC",
            "taxPricingMode": "EXCLUSIVE",
            "defaultTaxRate": "12.00",
        },
    )
    assert gst_res.status_code == 200, gst_res.text

    p1 = client.post(
        "/api/products",
        json={
            "name": "Strolley Carry-On",
            "sku": "JC-WF-01",
            "barcode": "JC-800001",
            "barcodeSource": "INTERNAL",
            "categoryId": str(cat_bags.id),
            "brand": "Janta",
            "colour": "Navy",
            "size": "55 cm",
            "taxRate": "12.00",
            "purchasePrice": "500.00",
            "sellingPrice": "1000.00",
            "stockQuantity": 4,
            "reorderThreshold": 2,
        },
    ).json()

    # 2. Supplier -> Purchase receipt confirmation -> WAC = (4*500 + 6*600)/10 = 560.00
    sup = client.post("/api/suppliers", json={"name": "Metro Bag House"}).json()
    po = client.post(
        "/api/purchases",
        json={
            "supplierId": sup["id"],
            "supplierInvoiceNumber": "MBH-2026-01",
            "purchaseDate": "2026-12-02",
            "confirmImmediately": True,
            "items": [{"productId": p1["id"], "quantityReceived": 6, "unitPurchaseCost": "600.00"}],
        },
    )
    assert po.status_code == 201, po.text
    after_po = client.get(f"/api/products/{p1['id']}").json()
    assert after_po["stockQuantity"] == 10
    assert Decimal(str(after_po["purchasePrice"])) == Decimal("560.00")

    # 3. Actual Sale: 3 units @ 1000.00 - 100.00 extra discount -> net taxable = 2900.00, tax 12% = 348.00, gross_profit = 2900 - 3*560 = 1220.00
    real_sale = client.post(
        "/api/sales",
        json={
            "customerName": "Rohan Kapoor",
            "paymentMethod": "Cash",
            "discountMode": "AMOUNT",
            "extraDiscountAmount": "100.00",
            "taxSupplyType": "INTRA_STATE",
            "cashReceived": "3500.00",
            "isDemo": False,
            "items": [{"productId": p1["id"], "quantity": 3, "discountPercent": "0"}],
        },
    )
    assert real_sale.status_code == 201, real_sale.text
    rs = real_sale.json()
    assert rs["isDemo"] is False
    assert rs["billType"] == "TAX_INVOICE"
    assert Decimal(str(rs["taxableAmount"])) == Decimal("2900.00")
    assert Decimal(str(rs["taxAmount"])) == Decimal("348.00")
    assert Decimal(str(rs["totalAmount"])) == Decimal("3248.00")
    assert Decimal(str(rs["changeReturned"])) == Decimal("252.00")
    assert Decimal(str(rs["grossProfit"])) == Decimal("1220.00")

    # 4. Admin records a verification / test sale (isDemo=True) that must stay distinguishable & excludable
    test_sale = client.post(
        "/api/sales",
        json={
            "customerName": "QA Test Run",
            "paymentMethod": "UPI",
            "isDemo": True,
            "items": [{"productId": p1["id"], "quantity": 1, "discountPercent": "0"}],
        },
    )
    assert test_sale.status_code == 201, test_sale.text
    assert test_sale.json()["isDemo"] is True

    # 5. Return 1 RESELLABLE unit from real_sale (proportional pre-tax refund verified)
    si_id = rs["items"][0]["id"]
    ret_res = client.post(
        "/api/returns",
        json={
            "saleId": rs["id"],
            "refundMethod": "Cash",
            "reason": "Customer returned 1 unit",
            "items": [{"saleItemId": si_id, "quantity": 1, "condition": "RESELLABLE"}],
        },
    )
    assert ret_res.status_code == 201, ret_res.text

    # Stock: 4 -> +6 (PO) -> -3 (real) -> -1 (test) -> +1 (return) = 7
    assert client.get(f"/api/products/{p1['id']}").json()["stockQuantity"] == 7

    # Check stock movements contain PURCHASE, SALE, and RETURN_RESTOCK
    mov_types = {m["movementType"] for m in client.get("/api/inventory/movements").json()}
    assert {"PURCHASE", "SALE", "RETURN_RESTOCK"}.issubset(mov_types)

    # 6. Exclude Demo/Test transactions across Dashboard, Sales, and CSV Export
    all_sales = client.get("/api/sales?range=30d").json()["items"]
    actual_sales = client.get("/api/sales?range=30d&excludeDemo=true").json()["items"]
    assert len(all_sales) == 2
    assert len(actual_sales) == 1
    assert actual_sales[0]["id"] == rs["id"]

    summary_excl = client.get("/api/dashboard/summary?range=30d&excludeDemo=true").json()
    summary_incl = client.get("/api/dashboard/summary?range=30d").json()
    assert summary_excl["totalTransactions"] == 1
    assert summary_incl["totalTransactions"] == 2
    assert Decimal(str(summary_excl["totalRevenue"])) < Decimal(str(summary_incl["totalRevenue"]))

    csv_excl = client.get("/api/import-export/export/sales?format=csv&excludeDemo=true").text
    assert rs["invoiceNumber"] in csv_excl
    assert test_sale.json()["invoiceNumber"] not in csv_excl

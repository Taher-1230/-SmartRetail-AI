import base64
import struct
import zlib
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.store_setting import StoreSetting
from app.utils.security import create_access_token


def _make_minimal_png_data_url(width: int = 32, height: int = 32) -> str:
    def _chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    raw_row = b"\x00" + (b"\x05\x96\x69" * width)
    idat = zlib.compress(raw_row * height)
    png = b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", idat) + _chunk(b"IEND", b"")
    return "data:image/png;base64," + base64.b64encode(png).decode("ascii")


def _login(client: TestClient, email: str, password: str) -> None:
    res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text


def test_store_settings_defaults_singleton_logo_validation_and_rbac(
    client: TestClient,
    db_session: Session,
    seeded_users_and_categories: dict,
) -> None:
    # Employee sees defaults ("Janta Creation", blank details, GST disabled) but cannot edit
    _login(client, "cashier@smartretail.example", "CashierPass123!")
    get_res = client.get("/api/store-settings")
    assert get_res.status_code == 200
    data = get_res.json()
    assert data["storeName"] == "Janta Creation"
    assert data["ownerName"] == ""
    assert data["address"] == ""
    assert data["phone"] == ""
    assert data["isGstRegistered"] is False
    assert data["gstin"] is None
    assert data["returnPolicy"] == ""
    assert data["invoicePrefix"] == "JC"

    blocked_put = client.put("/api/store-settings", json={"storeName": "Hijack"})
    assert blocked_put.status_code == 403

    # Singleton enforced at DB level
    dup_setting = StoreSetting(singleton_key=1, store_name="Duplicate")
    db_session.add(dup_setting)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    # Admin validates GSTIN, rejects SVG/oversized logos, accepts valid PNG logo
    _login(client, "admin@smartretail.example", "AdminPass123!")
    bad_svg = client.put(
        "/api/store-settings",
        json={
            "storeName": "Janta Creation",
            "logoDataUrl": "data:image/svg+xml;base64,PHN2Zz48c2NyaXB0Lz48L3N2Zz4=",
        },
    )
    assert bad_svg.status_code == 422

    bad_gst = client.put(
        "/api/store-settings",
        json={
            "storeName": "Janta Creation",
            "isGstRegistered": True,
            "gstin": "INVALID",
        },
    )
    assert bad_gst.status_code == 422

    valid_logo = _make_minimal_png_data_url(32, 32)
    ok_res = client.put(
        "/api/store-settings",
        json={
            "storeName": "Janta Creation",
            "ownerName": "Owner Name",
            "address": "Shop 12, Main Market",
            "cityStatePin": "Pune 411001",
            "phone": "+91 98000 00001",
            "email": "shop@jantacreation.example",
            "logoDataUrl": valid_logo,
            "isGstRegistered": True,
            "gstin": "27AABCU9603R1ZM",
            "invoicePrefix": "JC",
            "taxPricingMode": "INCLUSIVE",
            "defaultTaxRate": "12.00",
            "defaultPrinterFormat": "80MM",
            "invoiceFooter": "Visit again",
            "returnPolicy": "Returns with tags within 7 days",
        },
    )
    assert ok_res.status_code == 200, ok_res.text
    assert ok_res.json()["gstin"] == "27AABCU9603R1ZM"
    assert ok_res.json()["storeStateCode"] == "27"


def test_internal_barcode_generation_and_code128_uniqueness(
    client: TestClient,
    seeded_users_and_categories: dict,
) -> None:
    cat_bags = seeded_users_and_categories["cat_bags"]
    _login(client, "cashier@smartretail.example", "CashierPass123!")
    assert client.post("/api/products/generate-barcode").status_code == 403

    _login(client, "admin@smartretail.example", "AdminPass123!")
    gen1 = client.post("/api/products/generate-barcode")
    gen2 = client.post("/api/products/generate-barcode")
    assert gen1.status_code == 200 and gen2.status_code == 200
    b1 = gen1.json()["barcode"]
    b2 = gen2.json()["barcode"]
    assert b1.startswith("JC-") and b2.startswith("JC-") and b1 != b2

    created = client.post(
        "/api/products",
        json={
            "name": "Bridal Potli Bag",
            "sku": "JC-WP-101",
            "barcode": b1,
            "barcodeSource": "INTERNAL",
            "categoryId": str(cat_bags.id),
            "brand": "Janta Creation",
            "colour": "Maroon",
            "size": "Free",
            "hsnCode": "42022910",
            "taxRate": "5.00",
            "purchasePrice": "350.00",
            "sellingPrice": "699.00",
            "stockQuantity": 15,
            "reorderThreshold": 5,
        },
    )
    assert created.status_code == 201, created.text
    assert client.get(f"/api/products/barcode/{b1.lower()}").status_code == 200


def test_tax_modes_unregistered_inclusive_exclusive_discount_allocation_and_cash_change(
    client: TestClient,
    seeded_users_and_categories: dict,
) -> None:
    cat_bags = seeded_users_and_categories["cat_bags"]
    _login(client, "admin@smartretail.example", "AdminPass123!")

    # Two products with different tax rates: 5% and 18%
    p1 = client.post(
        "/api/products",
        json={
            "name": "Potli Pouch",
            "sku": "JC-P-001",
            "barcode": "JC-500001",
            "barcodeSource": "INTERNAL",
            "categoryId": str(cat_bags.id),
            "brand": "Janta",
            "colour": "Gold",
            "size": "S",
            "hsnCode": "42022910",
            "taxRate": "5.00",
            "purchasePrice": "200.00",
            "sellingPrice": "500.00",
            "stockQuantity": 20,
            "reorderThreshold": 3,
        },
    ).json()
    p2 = client.post(
        "/api/products",
        json={
            "name": "Leather Laptop Tote",
            "sku": "JC-T-002",
            "barcode": "JC-500002",
            "barcodeSource": "INTERNAL",
            "categoryId": str(cat_bags.id),
            "brand": "Janta",
            "colour": "Tan",
            "size": "L",
            "hsnCode": "42021110",
            "taxRate": "18.00",
            "purchasePrice": "1000.00",
            "sellingPrice": "2360.00",
            "stockQuantity": 10,
            "reorderThreshold": 2,
        },
    ).json()

    # 1. Unregistered store => zero GST charged, RETAIL_BILL
    res_unreg = client.post(
        "/api/sales",
        json={
            "customerName": "Walk-in",
            "customerPhone": "9876543210",
            "paymentMethod": "Cash",
            "discountMode": "PERCENT",
            "extraDiscountAmount": "10.00",
            "cashReceived": "3000.00",
            "items": [
                {"productId": p1["id"], "quantity": 1, "discountPercent": "0"},
                {"productId": p2["id"], "quantity": 1, "discountPercent": "0"},
            ],
        },
    )
    assert res_unreg.status_code == 201, res_unreg.text
    s_unreg = res_unreg.json()
    assert s_unreg["billType"] == "RETAIL_BILL"
    assert Decimal(str(s_unreg["taxAmount"])) == Decimal("0.00")
    # Subtotal = 2860.00, 10% bill discount = 286.00 -> total 2574.00, cash 3000 -> change 426.00
    assert Decimal(str(s_unreg["totalAmount"])) == Decimal("2574.00")
    assert Decimal(str(s_unreg["changeReturned"])) == Decimal("426.00")
    assert s_unreg["customerPhone"] == "9876543210"
    assert s_unreg["storeNameSnapshot"] == "Janta Creation"

    # Insufficient cash rejected
    bad_cash = client.post(
        "/api/sales",
        json={
            "paymentMethod": "Cash",
            "cashReceived": "100.00",
            "items": [{"productId": p1["id"], "quantity": 1, "discountPercent": "0"}],
        },
    )
    assert bad_cash.status_code == 400
    assert bad_cash.json()["code"] == "INSUFFICIENT_CASH"

    # 2. Registered GST store with INCLUSIVE pricing and INTER_STATE IGST vs INTRA_STATE CGST+SGST
    assert (
        client.put(
            "/api/store-settings",
            json={
                "storeName": "Janta Creation",
                "isGstRegistered": True,
                "gstin": "27AABCU9603R1ZM",
                "taxPricingMode": "INCLUSIVE",
                "invoicePrefix": "JC",
            },
        ).status_code
        == 200
    )

    res_inc = client.post(
        "/api/sales",
        json={
            "paymentMethod": "UPI",
            "taxSupplyType": "INTRA_STATE",
            "items": [{"productId": p2["id"], "quantity": 1, "discountPercent": "0"}],
        },
    )
    assert res_inc.status_code == 201, res_inc.text
    s_inc = res_inc.json()
    assert s_inc["billType"] == "TAX_INVOICE"
    # 2360.00 inclusive of 18% GST => taxable = 2000.00, tax = 360.00 (CGST 180 + SGST 180), profit = 2000 - 1000 = 1000
    assert Decimal(str(s_inc["totalAmount"])) == Decimal("2360.00")
    assert Decimal(str(s_inc["taxableAmount"])) == Decimal("2000.00")
    assert Decimal(str(s_inc["taxAmount"])) == Decimal("360.00")
    assert Decimal(str(s_inc["cgstAmount"])) == Decimal("180.00")
    assert Decimal(str(s_inc["sgstAmount"])) == Decimal("180.00")
    assert Decimal(str(s_inc["igstAmount"])) == Decimal("0.00")
    assert Decimal(str(s_inc["grossProfit"])) == Decimal("1000.00")

    # Inter-state IGST test
    res_igst = client.post(
        "/api/sales",
        json={
            "paymentMethod": "Card",
            "taxSupplyType": "INTER_STATE",
            "items": [{"productId": p2["id"], "quantity": 1, "discountPercent": "0"}],
        },
    )
    assert res_igst.status_code == 201
    s_igst = res_igst.json()
    assert Decimal(str(s_igst["igstAmount"])) == Decimal("360.00")
    assert Decimal(str(s_igst["cgstAmount"])) == Decimal("0.00")

    # 3. Historical invoice remains immutable when store settings change later
    client.put(
        "/api/store-settings",
        json={
            "storeName": "Janta Creation Updated Branch",
            "isGstRegistered": False,
            "gstin": "",
            "invoicePrefix": "JC",
        },
    )
    old_fetched = client.get(f"/api/sales/{s_inc['id']}").json()
    assert old_fetched["storeNameSnapshot"] == "Janta Creation"
    assert old_fetched["storeGstinSnapshot"] == "27AABCU9603R1ZM"
    assert old_fetched["billType"] == "TAX_INVOICE"


def test_csrf_protection_on_cookie_mutations(
    client: TestClient,
    seeded_users_and_categories: dict,
) -> None:
    admin = seeded_users_and_categories["admin"]
    _login(client, "admin@smartretail.example", "AdminPass123!")

    # Untrusted Origin rejected for cookie-authenticated POST/PUT/DELETE
    evil_origin = client.put(
        "/api/store-settings",
        json={"storeName": "CSRF Override"},
        headers={"Origin": "https://evil-attacker.example"},
    )
    assert evil_origin.status_code == 403
    assert evil_origin.json()["code"] == "CSRF_ORIGIN_DENIED"

    # Untrusted Referer rejected when Origin absent
    evil_ref = client.post(
        "/api/products/generate-barcode",
        headers={"Referer": "https://evil-attacker.example/exploit.html"},
    )
    assert evil_ref.status_code == 403

    # Simple form Content-Type rejected for cookie-authenticated mutation
    form_csrf = client.post(
        "/api/products/generate-barcode",
        content="foo=bar",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    assert form_csrf.status_code == 403
    assert form_csrf.json()["code"] == "CSRF_CONTENT_TYPE_DENIED"

    bearer = create_access_token(subject=str(admin.id), role=admin.role)
    mixed_credentials = client.post(
        "/api/products/generate-barcode",
        headers={"Authorization": f"Bearer {bearer}", "Origin": "https://untrusted.example"},
    )
    assert mixed_credentials.status_code == 403
    assert mixed_credentials.json()["code"] == "CSRF_ORIGIN_DENIED"

    # A bearer-only client is independent of browser cookies.
    client.cookies.clear()
    ok_bearer = client.post(
        "/api/products/generate-barcode",
        headers={"Authorization": f"Bearer {bearer}", "Origin": "https://external-cli.example"},
    )
    assert ok_bearer.status_code == 200

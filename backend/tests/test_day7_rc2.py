"""Regression tests for SmartRetail Day 7 RC.2 (BUG-005 Excel export & ISSUE-006 POS pricing)."""

from datetime import date, timedelta
from decimal import Decimal
import io

from openpyxl import load_workbook

from app.utils.business_time import business_date
from tests.test_restore_stabilization import HEADERS, ledger_workspace


def test_sales_xlsx_export_usability_returns_sheet_and_reconciliation(ledger_workspace):
    client, _paths = ledger_workspace
    today = business_date()

    def post(path, payload, key=None, status=201):
        headers = {**HEADERS, "Idempotency-Key": key} if key else HEADERS
        res = client.post(path, json=payload, headers=headers)
        assert res.status_code == status, (path, res.json())
        return res.json()

    assert client.put("/api/finance/settings", headers=HEADERS, json={"cashTrackingEnabled": True}).status_code == 200
    post("/api/cash-register/open", {"openingBalance": "5000"}, "rc2-xlsx-open")
    cat = post("/api/categories", {"name": "Travelling Bags"})
    prod = post("/api/products", {
        "name": "Premium Trolley Bag",
        "sku": "TB-1500",
        "barcode": "JC-150001",
        "categoryId": cat["id"],
        "sellingPrice": "1500",
        "purchasePrice": "1000",
        "taxRate": "0",
        "stockQuantity": 20,
        "brand": "Janta",
        "colour": "Black",
        "size": "Medium",
        "reorderThreshold": 4,
    })
    cust = post("/api/customers", {"name": "=SUM(1,2) Malicious Buyer", "phone": "09825000011", "creditPolicy": "UNLIMITED"})

    sale_udhaar = post("/api/sales", {
        "customerId": cust["id"],
        "paymentDueDate": str(today + timedelta(days=7)),
        "payments": [{"method": "Cash", "amount": "2000"}],
        "items": [{"productId": prod["id"], "quantity": 2}],
    }, "rc2-xlsx-udhaar")

    demo_sale = post("/api/sales", {
        "paymentMethod": "Cash",
        "cashReceived": "1500",
        "isDemo": True,
        "items": [{"productId": prod["id"], "quantity": 1}],
    }, "rc2-xlsx-demo")

    ret = post("/api/returns", {
        "saleId": sale_udhaar["id"],
        "refundMethod": "UPI",
        "reason": "Partial return for Excel sheet check",
        "items": [{"saleItemId": sale_udhaar["items"][0]["id"], "quantity": 1, "condition": "RESELLABLE"}],
    }, "rc2-xlsx-ret")
    assert ret["totalRefund"] == 1500

    xlsx_resp = client.get("/api/import-export/export/sales?format=xlsx&excludeDemo=true", headers=HEADERS)
    assert xlsx_resp.status_code == 200
    wb = load_workbook(io.BytesIO(xlsx_resp.content))
    try:
        assert wb.sheetnames == ["Sales", "Returns & Refunds"]

        ws = wb["Sales"]
        assert ws.freeze_panes == "A2"
        assert ws.auto_filter.ref == "A1:U2"
        headers = [ws.cell(1, c).value for c in range(1, 22)]
        assert ws.cell(1, 1).font.bold is True
        assert ws.column_dimensions["A"].width >= 12
        assert headers.index("PaidAmount") == 8
        assert headers.index("NetSalesAfterReturns") == 17

        # Only real sale exported (demo excluded)
        assert ws.max_row == 2
        assert ws.cell(2, 1).value == sale_udhaar["invoiceNumber"]
        assert ws.cell(2, 1).number_format == "@"
        assert ws.cell(2, 6).value == "09825000011"
        assert ws.cell(2, 6).number_format == "@"
        assert ws.cell(2, 5).value == "'=SUM(1,2) Malicious Buyer"  # formula injection neutralized
        assert ws.cell(2, 8).value == "PAID"
        assert Decimal(str(ws.cell(2, 9).value)) == Decimal("2000")
        assert ws.cell(2, 9).number_format == '"₹"#,##0.00'
        assert Decimal(str(ws.cell(2, 10).value)) == Decimal("0")
        assert Decimal(str(ws.cell(2, 16).value)) == Decimal("3000")  # InvoiceTotal
        assert Decimal(str(ws.cell(2, 17).value)) == Decimal("1500")  # ReturnedTotal
        assert Decimal(str(ws.cell(2, 18).value)) == Decimal("1500")  # NetSalesAfterReturns
        assert Decimal(str(ws.cell(2, 19).value)) == Decimal("1000")  # InvoiceGrossProfit
        assert Decimal(str(ws.cell(2, 20).value)) == Decimal("500")   # NetProfitAfterReturns

        ret_ws = wb["Returns & Refunds"]
        assert ret_ws.freeze_panes == "A2"
        assert ret_ws.max_row == 2
        assert ret_ws.cell(2, 1).value == ret["returnNumber"]
        assert ret_ws.cell(2, 2).value == sale_udhaar["invoiceNumber"]
        assert Decimal(str(ret_ws.cell(2, 9).value)) == Decimal("1500")
    finally:
        wb.close()

    # Without excludeDemo=true, demo sale is present too
    all_xlsx = client.get("/api/import-export/export/sales?format=xlsx", headers=HEADERS)
    wb_all = load_workbook(io.BytesIO(all_xlsx.content))
    try:
        invoices_in_sheet = {wb_all["Sales"].cell(r, 1).value for r in range(2, wb_all["Sales"].max_row + 1)}
        assert demo_sale["invoiceNumber"] in invoices_in_sheet
    finally:
        wb_all.close()


def test_issue006_pos_pricing_quantities_1_to_5_and_override_permissions(ledger_workspace):
    client, _paths = ledger_workspace
    cat = client.post("/api/categories", headers=HEADERS, json={"name": "Luggage"}).json()
    product = client.post("/api/products", headers=HEADERS, json={
        "name": "Premium Trolley Bag",
        "sku": "TB-ISSUE6",
        "barcode": "JC-666001",
        "categoryId": cat["id"],
        "sellingPrice": "1500",
        "purchasePrice": "1000",
        "taxRate": "0",
        "stockQuantity": 30,
        "brand": "Janta",
        "colour": "Black",
        "size": "Cabin",
        "reorderThreshold": 5,
    }).json()

    for qty in (1, 2, 3, 4, 5):
        preview = client.post("/api/sales/pricing-preview", headers=HEADERS, json={
            "paymentMethod": "Cash",
            "items": [{"productId": product["id"], "quantity": qty}],
        })
        assert preview.status_code == 200, preview.json()
        assert Decimal(str(preview.json()["totalAmount"])) == Decimal(str(qty * 1500))

        sale = client.post(
            "/api/sales",
            headers={**HEADERS, "Idempotency-Key": f"issue6-qty-{qty}"},
            json={
                "paymentMethod": "Cash",
                "cashReceived": str(qty * 1500),
                "items": [{"productId": product["id"], "quantity": qty}],
            },
        )
        assert sale.status_code == 201, sale.json()
        body = sale.json()
        assert Decimal(str(body["totalAmount"])) == Decimal(str(qty * 1500))
        assert Decimal(str(body["grossProfit"])) == Decimal(str(qty * 500))
        assert Decimal(str(body["items"][0]["unitPrice"])) == Decimal("1500")

    # Repeated individual barcode-scan line items (4 × qty 1) aggregate cleanly without double-multiplying
    repeated = client.post(
        "/api/sales",
        headers={**HEADERS, "Idempotency-Key": "issue6-repeated-4"},
        json={
            "paymentMethod": "UPI",
            "items": [{"productId": product["id"], "quantity": 1} for _ in range(4)],
        },
    )
    assert repeated.status_code == 201, repeated.json()
    assert repeated.json()["items"][0]["quantity"] == 4
    assert Decimal(str(repeated.json()["totalAmount"])) == Decimal("6000")
    assert Decimal(str(repeated.json()["grossProfit"])) == Decimal("2000")

    # Explicit admin unit-price override of 6000 for qty 4 produces 24000 / 20000 GP ONLY with approval reason
    missing_reason = client.post(
        "/api/sales",
        headers={**HEADERS, "Idempotency-Key": "issue6-override-no-reason"},
        json={
            "paymentMethod": "Cash",
            "cashReceived": "24000",
            "items": [{"productId": product["id"], "quantity": 4, "unitPriceOverride": "6000"}],
        },
    )
    assert missing_reason.status_code == 403 and missing_reason.json()["code"] == "PRICE_OVERRIDE_FORBIDDEN"

    with_reason = client.post(
        "/api/sales",
        headers={**HEADERS, "Idempotency-Key": "issue6-override-approved"},
        json={
            "paymentMethod": "Cash",
            "cashReceived": "24000",
            "pricingApprovalReason": "Test intentional per-unit override reproduction",
            "items": [{"productId": product["id"], "quantity": 4, "unitPriceOverride": "6000"}],
        },
    )
    assert with_reason.status_code == 201, with_reason.json()
    assert Decimal(str(with_reason.json()["totalAmount"])) == Decimal("24000")
    assert Decimal(str(with_reason.json()["grossProfit"])) == Decimal("20000")

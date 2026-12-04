"""Bulk CSV/XLSX import & export service with zip-bomb and formula-injection protection."""
import csv
import io
import zipfile
from decimal import Decimal, InvalidOperation
from typing import Any

from openpyxl import Workbook, load_workbook
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.database import run_in_write_transaction
from app.dependencies.auth import revalidate_actor
from app.models.category import Category
from app.models.product import Product
from app.models.purchase import Purchase, PurchaseItem
from app.models.sale import Sale
from app.models.stock_movement import StockMovement
from app.models.user import User
from app.schemas.import_export import (
    ImportConfirmRowInput,
    ImportPreviewResponse,
    ImportRowPreview,
)
from app.schemas.product import BARCODE_PATTERN, HSN_PATTERN, SKU_PATTERN
from app.services import counter_service, store_setting_service
from app.utils.errors import ApiError
from app.utils.money import q4
from app.utils.security import TokenClaims

MAX_UPLOAD_BYTES = 2 * 1024 * 1024  # 2 MB
MAX_XLSX_UNCOMPRESSED_BYTES = 15 * 1024 * 1024  # 15 MB zip-bomb limit
MAX_IMPORT_ROWS = 2000

TEMPLATE_HEADERS = [
    "sku",
    "name",
    "barcode",
    "barcodeSource",
    "category",
    "brand",
    "colour",
    "size",
    "hsnCode",
    "taxRate",
    "purchasePrice",
    "sellingPrice",
    "stockQuantity",
    "reorderThreshold",
]

SAMPLE_TEMPLATE_ROW = [
    "JC-BAG-901",
    "Heritage Floral Handloom Tote",
    "",
    "INTERNAL",
    "Handbags",
    "Janta Creation",
    "Maroon",
    "Medium",
    "42022220",
    "5.00",
    "420.00",
    "799.00",
    "12",
    "4",
]

FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def sanitize_spreadsheet_cell(value: Any) -> Any:
    """Neutralize spreadsheet formula injection by prefixing unsafe leading tokens with apostrophe."""
    if not isinstance(value, str):
        return value
    if value.startswith(FORMULA_PREFIXES):
        return "'" + value
    return value


def _validate_xlsx_archive(raw_bytes: bytes) -> None:
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise ApiError(413, "Uploaded file exceeds 2 MB limit.", "FILE_TOO_LARGE")
    bio = io.BytesIO(raw_bytes)
    if not zipfile.is_zipfile(bio):
        raise ApiError(400, "Invalid XLSX archive format.", "INVALID_XLSX")
    bio.seek(0)
    with zipfile.ZipFile(bio, "r") as zf:
        total_uncompressed = 0
        for info in zf.infolist():
            if info.file_size < 0 or info.compress_size < 0:
                raise ApiError(400, "Corrupt XLSX archive entry.", "INVALID_XLSX")
            total_uncompressed += info.file_size
            if total_uncompressed > MAX_XLSX_UNCOMPRESSED_BYTES:
                raise ApiError(
                    400,
                    "XLSX archive rejected: decompressed content exceeds 15 MB safety limit.",
                    "XLSX_BOMB_DETECTED",
                )


def _read_tabular_rows(filename: str, raw_bytes: bytes) -> list[tuple[int, dict[str, str]]]:
    if len(raw_bytes) == 0:
        raise ApiError(400, "Uploaded file is empty.", "EMPTY_FILE")
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise ApiError(413, "Uploaded file exceeds 2 MB size limit.", "FILE_TOO_LARGE")

    lower_name = filename.lower()
    rows_out: list[tuple[int, dict[str, str]]] = []

    if lower_name.endswith(".csv"):
        try:
            decoded = raw_bytes.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ApiError(400, "CSV must be UTF-8 encoded.", "INVALID_ENCODING") from exc
        reader = csv.DictReader(io.StringIO(decoded))
        if not reader.fieldnames:
            raise ApiError(400, "CSV header row is missing.", "INVALID_HEADER")
        for idx, raw_row in enumerate(reader, start=2):
            if len(rows_out) >= MAX_IMPORT_ROWS:
                raise ApiError(400, f"Maximum {MAX_IMPORT_ROWS} rows per import.", "TOO_MANY_ROWS")
            cleaned = {(k or "").strip(): (v or "").strip() for k, v in raw_row.items() if k is not None}
            rows_out.append((idx, cleaned))
        return rows_out

    if lower_name.endswith(".xlsx"):
        _validate_xlsx_archive(raw_bytes)
        wb = load_workbook(io.BytesIO(raw_bytes), read_only=True, data_only=True)
        try:
            ws = wb.active
            iterator = ws.iter_rows(values_only=True)
            header_raw = next(iterator, None)
            if not header_raw:
                raise ApiError(400, "XLSX header row is missing.", "INVALID_HEADER")
            headers = [str(h or "").strip() for h in header_raw]
            for idx, vals in enumerate(iterator, start=2):
                if len(rows_out) >= MAX_IMPORT_ROWS:
                    raise ApiError(400, f"Maximum {MAX_IMPORT_ROWS} rows per import.", "TOO_MANY_ROWS")
                if not any(v is not None and str(v).strip() != "" for v in vals):
                    continue
                row_dict = {
                    headers[i]: ("" if i >= len(vals) or vals[i] is None else str(vals[i]).strip())
                    for i in range(len(headers))
                    if headers[i]
                }
                rows_out.append((idx, row_dict))
        finally:
            wb.close()
        return rows_out

    raise ApiError(400, "Unsupported file format. Upload .csv or .xlsx.", "UNSUPPORTED_FORMAT")


def _validate_normalized_rows(
    db: Session,
    raw_entries: list[tuple[int, dict[str, str]]],
) -> list[ImportRowPreview]:
    categories = {c.name.lower(): c.name for c in db.scalars(select(Category)).all()}
    existing_skus = {s.lower() for s in db.scalars(select(Product.sku)).all()}
    existing_barcodes = {b.upper() for b in db.scalars(select(Product.barcode)).all()}

    seen_skus: set[str] = set()
    seen_barcodes: set[str] = set()
    previews: list[ImportRowPreview] = []

    for row_num, raw in raw_entries:
        errors: list[str] = []
        sku = raw.get("sku", "").strip().upper()
        name = raw.get("name", "").strip()
        barcode = raw.get("barcode", "").strip()
        source_raw = (raw.get("barcodeSource") or ("INTERNAL" if not barcode else "MANUFACTURER")).strip().upper()
        barcode_source = "INTERNAL" if source_raw == "INTERNAL" else "MANUFACTURER"
        if source_raw not in {"INTERNAL", "MANUFACTURER"}:
            errors.append("barcodeSource must be INTERNAL or MANUFACTURER.")

        if not SKU_PATTERN.match(sku):
            errors.append("Invalid SKU (3-64 letters, digits, hyphens).")
        elif sku.lower() in existing_skus:
            errors.append(f'SKU "{sku}" already exists in database (overwrite disallowed).')
        elif sku.lower() in seen_skus:
            errors.append(f'Duplicate SKU "{sku}" inside uploaded file.')
        else:
            seen_skus.add(sku.lower())

        if len(name) < 2:
            errors.append("Product name must be at least 2 characters.")

        if barcode:
            if not BARCODE_PATTERN.match(barcode):
                errors.append("Barcode must match 4-64 Code 128 characters.")
            elif barcode.upper() in existing_barcodes:
                errors.append(f'Barcode "{barcode}" already exists in database.')
            elif barcode.upper() in seen_barcodes:
                errors.append(f'Duplicate barcode "{barcode}" inside uploaded file.')
            else:
                seen_barcodes.add(barcode.upper())
        elif barcode_source == "MANUFACTURER":
            errors.append("Manufacturer barcode cannot be empty (or set barcodeSource=INTERNAL to auto-generate).")

        cat_raw = raw.get("category", "").strip()
        canonical_cat = categories.get(cat_raw.lower())
        if not canonical_cat:
            errors.append(f'Unknown category "{cat_raw}".')

        brand = raw.get("brand", "").strip()
        colour = raw.get("colour", "").strip()
        size = raw.get("size", "").strip()
        if not brand or not colour or not size:
            errors.append("brand, colour, and size are required.")

        hsn = raw.get("hsnCode", "").strip() or None
        if hsn and not HSN_PATTERN.match(hsn):
            errors.append("HSN must be 4-8 digits.")

        try:
            tax_rate = Decimal(raw.get("taxRate") or "0")
            if tax_rate < 0 or tax_rate > 28:
                errors.append("taxRate must be between 0 and 28.")
        except InvalidOperation:
            tax_rate = Decimal("0.00")
            errors.append("taxRate must be numeric.")

        try:
            purchase_price = Decimal(raw.get("purchasePrice", ""))
            if purchase_price <= 0:
                errors.append("purchasePrice must be > 0.")
        except InvalidOperation:
            purchase_price = Decimal("0.00")
            errors.append("purchasePrice must be a valid decimal.")

        try:
            selling_price = Decimal(raw.get("sellingPrice", ""))
            if selling_price <= 0:
                errors.append("sellingPrice must be > 0.")
        except InvalidOperation:
            selling_price = Decimal("0.00")
            errors.append("sellingPrice must be a valid decimal.")

        if purchase_price > 0 and selling_price > 0 and selling_price < purchase_price:
            errors.append("sellingPrice cannot be lower than purchasePrice.")

        try:
            stock_qty = int(raw.get("stockQuantity") or "0")
            if stock_qty < 0:
                errors.append("stockQuantity cannot be negative.")
        except ValueError:
            stock_qty = 0
            errors.append("stockQuantity must be an integer.")

        try:
            threshold = int(raw.get("reorderThreshold") or "5")
            if threshold < 0:
                errors.append("reorderThreshold cannot be negative.")
        except ValueError:
            threshold = 5
            errors.append("reorderThreshold must be an integer.")

        previews.append(
            ImportRowPreview(
                row_number=row_num,
                sku=sku,
                name=name,
                barcode=barcode,
                barcode_source=barcode_source,  # type: ignore[arg-type]
                category=canonical_cat or cat_raw,
                brand=brand,
                colour=colour,
                size=size,
                hsn_code=hsn,
                tax_rate=tax_rate,
                purchase_price=purchase_price,
                selling_price=selling_price,
                stock_quantity=stock_qty,
                reorder_threshold=threshold,
                valid=len(errors) == 0,
                errors=errors,
            )
        )

    return previews


def preview_product_import(db: Session, filename: str, raw_bytes: bytes) -> ImportPreviewResponse:
    parsed = _read_tabular_rows(filename, raw_bytes)
    previews = _validate_normalized_rows(db, parsed)
    valid_cnt = sum(1 for r in previews if r.valid)
    return ImportPreviewResponse(
        total_rows=len(previews),
        valid_count=valid_cnt,
        invalid_count=len(previews) - valid_cnt,
        rows=previews,
    )


def confirm_product_import(
    db: Session,
    rows: list[ImportConfirmRowInput],
    admin: User | None = None,
    *,
    claims: TokenClaims | None = None,
) -> int:
    """Revalidate every submitted row inside write lock before committing new SKUs."""
    raw_entries = [
        (
            idx + 1,
            {
                "sku": r.sku,
                "name": r.name,
                "barcode": r.barcode,
                "barcodeSource": r.barcode_source,
                "category": r.category,
                "brand": r.brand,
                "colour": r.colour,
                "size": r.size,
                "hsnCode": r.hsn_code or "",
                "taxRate": str(r.tax_rate),
                "purchasePrice": str(r.purchase_price),
                "sellingPrice": str(r.selling_price),
                "stockQuantity": str(r.stock_quantity),
                "reorderThreshold": str(r.reorder_threshold),
            },
        )
        for idx, r in enumerate(rows)
    ]

    def _op(tx_db: Session) -> int:
        actor = revalidate_actor(tx_db, claims=claims, actor=admin, require_admin=True)
        revalidated = _validate_normalized_rows(tx_db, raw_entries)
        bad = [r for r in revalidated if not r.valid]
        if bad:
            first = bad[0]
            raise ApiError(
                422,
                f"Row {first.row_number} ({first.sku or 'unknown'}) failed server validation: {'; '.join(first.errors)}",
                "IMPORT_VALIDATION_FAILED",
            )

        cat_map = {c.name.lower(): c for c in tx_db.scalars(select(Category)).all()}
        store = store_setting_service.get_or_create_store_setting(tx_db)

        created = 0
        for row in revalidated:
            category = cat_map[row.category.lower()]
            barcode_val = row.barcode or counter_service.next_internal_barcode(tx_db, store.invoice_prefix)
            prod = Product(
                name=row.name,
                sku=row.sku,
                barcode=barcode_val,
                barcode_source=row.barcode_source,
                category_id=category.id,
                brand=row.brand,
                colour=row.colour,
                size=row.size,
                hsn_code=row.hsn_code,
                tax_rate=row.tax_rate,
                purchase_price=row.purchase_price,
                purchase_price_exact=q4(row.purchase_price),
                selling_price=row.selling_price,
                stock_quantity=row.stock_quantity,
                reorder_threshold=row.reorder_threshold,
                is_active=True,
                is_demo=False,
            )
            tx_db.add(prod)
            tx_db.flush()
            if row.stock_quantity > 0:
                tx_db.add(
                    StockMovement(
                        product_id=prod.id,
                        actor_id=actor.id,
                        movement_type="RESTOCK",
                        previous_quantity=0,
                        quantity_change=row.stock_quantity,
                        new_quantity=row.stock_quantity,
                        unit_cost_snapshot=row.purchase_price,
                        reason="Bulk product import initial stock",
                        is_demo=False,
                    )
                )
            created += 1

        return created

    return run_in_write_transaction(db, _op)


def build_tabular_bytes(
    headers: list[str],
    rows: list[list[Any]],
    *,
    fmt: str,
    sheet_name: str = "Data",
) -> tuple[bytes, str]:
    safe_rows = [[sanitize_spreadsheet_cell(cell) for cell in row] for row in rows]
    if fmt == "xlsx":
        wb = Workbook()
        ws = wb.active
        ws.title = sheet_name
        ws.append([sanitize_spreadsheet_cell(h) for h in headers])
        for row in safe_rows:
            ws.append(row)
        out = io.BytesIO()
        wb.save(out)
        wb.close()
        return out.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

    sio = io.StringIO()
    writer = csv.writer(sio)
    writer.writerow([sanitize_spreadsheet_cell(h) for h in headers])
    writer.writerows(safe_rows)
    return sio.getvalue().encode("utf-8"), "text/csv; charset=utf-8"


def export_entity(
    db: Session,
    *,
    entity: str,
    fmt: str,
    user: User,
    exclude_demo: bool = False,
) -> tuple[bytes, str, str]:
    is_admin = user.role == "admin"
    if entity in {"sales", "purchases"} and not is_admin:
        raise ApiError(
            403,
            "Administrator permission is required to export sales or purchase financial records.",
            "FORBIDDEN",
        )

    if entity == "products":
        prods = db.scalars(
            select(Product).options(joinedload(Product.category)).where(Product.is_active.is_(True)).order_by(Product.name.asc())
        ).unique().all()
        headers = [
            "SKU",
            "Name",
            "Barcode",
            "Source",
            "Category",
            "Brand",
            "Colour",
            "Size",
            "HSN",
            "TaxRate%",
            *(["PurchasePrice"] if is_admin else []),
            "SellingPrice",
            "Stock",
            "ReorderThreshold",
        ]
        rows = [
            [
                p.sku,
                p.name,
                p.barcode,
                p.barcode_source,
                p.category.name if p.category else "",
                p.brand,
                p.colour,
                p.size,
                p.hsn_code or "",
                str(p.tax_rate),
                *([str(p.purchase_price)] if is_admin else []),
                str(p.selling_price),
                p.stock_quantity,
                p.reorder_threshold,
            ]
            for p in prods
        ]
        data, media = build_tabular_bytes(headers, rows, fmt=fmt, sheet_name="Products")
        return data, media, f"smartretail_products.{fmt}"

    if entity == "inventory":
        prods = db.scalars(
            select(Product).options(joinedload(Product.category)).where(Product.is_active.is_(True)).order_by(Product.stock_quantity.asc())
        ).unique().all()
        headers = [
            "SKU",
            "Product",
            "Category",
            "Stock",
            "ReorderThreshold",
            *(["UnitCost", "CostValuation"] if is_admin else []),
            "SellingPrice",
            "RetailValuation",
        ]
        rows = [
            [
                p.sku,
                p.name,
                p.category.name if p.category else "",
                p.stock_quantity,
                p.reorder_threshold,
                *(
                    [str(p.purchase_price), str(p.purchase_price * p.stock_quantity)]
                    if is_admin
                    else []
                ),
                str(p.selling_price),
                str(p.selling_price * p.stock_quantity),
            ]
            for p in prods
        ]
        data, media = build_tabular_bytes(headers, rows, fmt=fmt, sheet_name="Inventory")
        return data, media, f"smartretail_inventory.{fmt}"

    if entity == "sales":
        sales_stmt = select(Sale).options(joinedload(Sale.cashier))
        if exclude_demo:
            sales_stmt = sales_stmt.where(Sale.is_demo.is_(False), Sale.bill_type != "LEGACY_DEMO")
        sales = db.scalars(sales_stmt.order_by(Sale.created_at.desc())).unique().all()
        headers = [
            "InvoiceNumber",
            "DateTime",
            "BillType",
            "IsDemo",
            "Customer",
            "Phone",
            "PaymentMethod",
            "Subtotal",
            "DiscountTotal",
            "TaxableRevenue",
            "TaxAmount",
            "GrandTotal",
            "GrossProfit",
            "Cashier",
        ]
        rows = [
            [
                s.invoice_number,
                s.created_at.isoformat(),
                s.bill_type,
                "TRUE" if (s.is_demo or s.bill_type == "LEGACY_DEMO") else "FALSE",
                s.customer_name,
                s.customer_phone or "",
                s.payment_method,
                str(s.subtotal),
                str(s.discount_total),
                str(s.taxable_amount if s.taxable_amount is not None else s.total_amount - s.tax_amount),
                str(s.tax_amount),
                str(s.total_amount),
                str(s.gross_profit),
                s.cashier.name if s.cashier else "",
            ]
            for s in sales
        ]
        data, media = build_tabular_bytes(headers, rows, fmt=fmt, sheet_name="Sales")
        return data, media, f"smartretail_sales.{fmt}"

    if entity == "purchases":
        pos = db.scalars(
            select(Purchase)
            .options(joinedload(Purchase.supplier), joinedload(Purchase.items).joinedload(PurchaseItem.product))
            .order_by(Purchase.created_at.desc())
        ).unique().all()
        headers = [
            "PurchaseRef",
            "Supplier",
            "SupplierInvoice",
            "PurchaseDate",
            "Status",
            "Subtotal",
            "TaxAmount",
            "TotalAmount",
            "Notes",
        ]
        rows = [
            [
                p.purchase_ref,
                p.supplier.name if p.supplier else "",
                p.supplier_invoice_number,
                p.purchase_date.isoformat(),
                p.status,
                str(p.subtotal),
                str(p.tax_amount),
                str(p.total_amount),
                p.notes,
            ]
            for p in pos
        ]
        data, media = build_tabular_bytes(headers, rows, fmt=fmt, sheet_name="Purchases")
        return data, media, f"smartretail_purchases.{fmt}"

    raise ApiError(400, f'Unknown export entity "{entity}".', "INVALID_EXPORT_ENTITY")

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Literal

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, selectinload

from app.database import run_in_write_transaction
from app.dependencies.auth import revalidate_actor
from app.models.product import Product
from app.models.sale import Sale, SaleItem
from app.models.stock_movement import StockMovement
from app.models.user import User
from app.schemas.sale import SaleCreateRequest, SaleItemRead, SaleRead
from app.services import counter_service, store_setting_service
from app.utils.errors import ApiError
from app.utils.money import q2
from app.utils.security import TokenClaims
from app.utils.tax import TaxLineInput, compute_sale_totals


def to_sale_read(sale: Sale, *, include_profit: bool = True) -> SaleRead:
    return SaleRead(
        id=sale.id,
        invoice_number=sale.invoice_number,
        created_at=sale.created_at,
        customer_name=sale.customer_name,
        customer_phone=sale.customer_phone,
        payment_method=sale.payment_method,  # type: ignore[arg-type]
        bill_type=sale.bill_type,  # type: ignore[arg-type]
        discount_mode=sale.discount_mode,  # type: ignore[arg-type]
        extra_discount_input=sale.extra_discount_input,
        items=[
            SaleItemRead(
                id=item.id,
                product_id=item.product_id,
                product_name=item.product_name_snapshot,
                sku=item.sku_snapshot,
                barcode=item.barcode_snapshot,
                category=item.category_name_snapshot,
                hsn_code=item.hsn_code_snapshot,
                quantity=item.quantity,
                unit_cost=item.unit_purchase_cost if include_profit else None,
                unit_price=item.unit_selling_price,
                discount_amount=item.discount_amount,
                extra_discount_allocated=item.extra_discount_allocated,
                tax_rate=item.tax_rate_snapshot,
                tax_mode=item.tax_mode_snapshot,
                taxable_value=item.taxable_value,
                tax_amount=item.tax_amount,
                cgst_amount=item.cgst_amount,
                sgst_amount=item.sgst_amount,
                igst_amount=item.igst_amount,
                line_total=item.line_total,
            )
            for item in sale.items
        ],
        subtotal=sale.subtotal,
        discount_total=sale.discount_total,
        taxable_amount=sale.taxable_amount,
        tax_amount=sale.tax_amount,
        cgst_amount=sale.cgst_amount,
        sgst_amount=sale.sgst_amount,
        igst_amount=sale.igst_amount,
        tax_supply_type=sale.tax_supply_type,  # type: ignore[arg-type]
        tax_pricing_mode_snapshot=sale.tax_pricing_mode_snapshot,
        total_amount=sale.total_amount,
        gross_profit=sale.gross_profit if include_profit else None,
        cash_received=sale.cash_received,
        change_returned=sale.change_returned,
        store_name_snapshot=sale.store_name_snapshot,
        store_owner_snapshot=sale.store_owner_snapshot,
        store_address_snapshot=sale.store_address_snapshot,
        store_city_snapshot=sale.store_city_snapshot,
        store_phone_snapshot=sale.store_phone_snapshot,
        store_email_snapshot=sale.store_email_snapshot,
        store_gstin_snapshot=sale.store_gstin_snapshot,
        store_gst_registered_snapshot=sale.store_gst_registered_snapshot,
        invoice_footer_snapshot=sale.invoice_footer_snapshot,
        return_policy_snapshot=sale.return_policy_snapshot,
        store_logo_snapshot=sale.store_logo_snapshot,
        currency_symbol_snapshot=sale.currency_symbol_snapshot,
        cashier_name=sale.cashier.name if sale.cashier else "Staff",
        is_demo=sale.is_demo,
    )


def create_sale_checkout(
    db: Session,
    payload: SaleCreateRequest,
    cashier: User | None = None,
    *,
    claims: TokenClaims | None = None,
    header_idempotency_key: str | None = None,
) -> SaleRead:
    idempotency_key = (header_idempotency_key or payload.idempotency_key or "").strip() or None

    requested_by_product: dict[uuid.UUID, tuple[int, Decimal]] = {}
    for item in payload.items:
        if item.product_id in requested_by_product:
            prev_qty, prev_disc = requested_by_product[item.product_id]
            requested_by_product[item.product_id] = (
                prev_qty + item.quantity,
                max(prev_disc, item.discount_percent),
            )
        else:
            requested_by_product[item.product_id] = (item.quantity, item.discount_percent)

    sorted_product_ids = sorted(requested_by_product.keys(), key=str)

    def _op(tx_db: Session) -> tuple[uuid.UUID, bool]:
        actor = revalidate_actor(tx_db, claims=claims, actor=cashier, require_admin=False)
        include_profit = actor.role == "admin"

        if idempotency_key is not None:
            existing_sale = tx_db.scalar(
                select(Sale)
                .options(joinedload(Sale.items), joinedload(Sale.cashier))
                .where(Sale.idempotency_key == idempotency_key)
            )
            if existing_sale is not None:
                return existing_sale.id, include_profit

        store = store_setting_service.get_or_create_store_setting(tx_db)

        stmt = (
            select(Product)
            .options(selectinload(Product.category))
            .where(Product.id.in_(sorted_product_ids))
            .order_by(Product.id)
            .execution_options(populate_existing=True)
        )
        if tx_db.get_bind().dialect.name == "postgresql":
            stmt = stmt.with_for_update(of=Product)

        locked_products = tx_db.scalars(stmt).all()
        product_map = {prod.id: prod for prod in locked_products}

        if len(product_map) != len(sorted_product_ids):
            missing = next(pid for pid in sorted_product_ids if pid not in product_map)
            raise ApiError(404, f"Product {missing} not found.", "PRODUCT_NOT_FOUND")

        tax_inputs: list[TaxLineInput] = []
        ordered_products: list[tuple[Product, int]] = []
        store_mode: Literal["EXCLUSIVE", "INCLUSIVE"] = (
            "INCLUSIVE" if store.tax_pricing_mode == "INCLUSIVE" else "EXCLUSIVE"
        )

        for pid in sorted_product_ids:
            product = product_map[pid]
            qty, discount_pct = requested_by_product[pid]

            if not product.is_active:
                raise ApiError(
                    400,
                    f'Product "{product.name}" is inactive and cannot be sold.',
                    "INACTIVE_PRODUCT",
                )

            if qty > product.stock_quantity:
                raise ApiError(
                    409,
                    f'Insufficient stock for "{product.name}". Requested {qty}, available {product.stock_quantity}.',
                    "INSUFFICIENT_STOCK",
                )

            item_mode: Literal["EXCLUSIVE", "INCLUSIVE"] = (
                product.tax_mode_override  # type: ignore[assignment]
                if product.tax_mode_override in {"EXCLUSIVE", "INCLUSIVE"}
                else store_mode
            )
            tax_inputs.append(
                TaxLineInput(
                    unit_selling_price=product.selling_price,
                    unit_purchase_cost=product.purchase_price,
                    quantity=qty,
                    discount_percent=discount_pct,
                    tax_rate=product.tax_rate,
                    tax_mode=item_mode,
                )
            )
            ordered_products.append((product, qty))

        try:
            computed = compute_sale_totals(
                tax_inputs,
                is_gst_registered=bool(store.is_gst_registered),
                discount_mode=payload.discount_mode,
                extra_discount_value=payload.extra_discount_amount,
                tax_supply_type=payload.tax_supply_type,
            )
        except ValueError as exc:
            raise ApiError(400, str(exc), "EXCESSIVE_DISCOUNT") from exc

        cash_received_val: Decimal | None = None
        change_returned_val: Decimal | None = None
        if payload.payment_method == "Cash" and payload.cash_received is not None:
            cash_received_val = q2(payload.cash_received)
            if cash_received_val < computed.total_amount:
                raise ApiError(
                    400,
                    f"Cash received ({cash_received_val}) is less than grand total ({computed.total_amount}).",
                    "INSUFFICIENT_CASH",
                )
            change_returned_val = cash_received_val - computed.total_amount

        sale_items: list[SaleItem] = []
        movement_records: list[tuple[Product, int, int, int]] = []
        for idx, (product, qty) in enumerate(ordered_products):
            line = computed.lines[idx]
            prev_stock = product.stock_quantity
            new_stock = prev_stock - qty
            product.stock_quantity = new_stock

            sale_items.append(
                SaleItem(
                    product_id=product.id,
                    product_name_snapshot=product.name,
                    sku_snapshot=product.sku,
                    barcode_snapshot=product.barcode,
                    category_name_snapshot=product.category.name if product.category else "",
                    hsn_code_snapshot=product.hsn_code,
                    quantity=qty,
                    unit_purchase_cost=product.purchase_price,
                    unit_selling_price=product.selling_price,
                    discount_amount=line.item_discount,
                    extra_discount_allocated=line.extra_discount_allocated,
                    tax_rate_snapshot=line.effective_tax_rate,
                    tax_mode_snapshot=line.effective_tax_mode,
                    taxable_value=line.taxable_value,
                    tax_amount=line.tax_amount,
                    cgst_amount=line.cgst_amount,
                    sgst_amount=line.sgst_amount,
                    igst_amount=line.igst_amount,
                    line_total=line.line_total,
                )
            )
            movement_records.append((product, prev_stock, -qty, new_stock))

        now = datetime.now(timezone.utc)
        invoice_number = counter_service.next_invoice_number(tx_db, store.invoice_prefix, now)
        is_demo_flag = bool(payload.is_demo and actor.role == "admin")

        sale = Sale(
            invoice_number=invoice_number,
            idempotency_key=idempotency_key,
            cashier_id=actor.id,
            customer_name=payload.customer_name,
            customer_phone=payload.customer_phone,
            payment_method=payload.payment_method,
            bill_type=computed.bill_type,
            discount_mode=payload.discount_mode,
            extra_discount_input=q2(payload.extra_discount_amount),
            subtotal=computed.subtotal,
            discount_total=computed.discount_total,
            taxable_amount=computed.taxable_amount,
            tax_amount=computed.tax_amount,
            cgst_amount=computed.cgst_amount,
            sgst_amount=computed.sgst_amount,
            igst_amount=computed.igst_amount,
            tax_supply_type=payload.tax_supply_type,
            tax_pricing_mode_snapshot=store_mode,
            total_amount=computed.total_amount,
            gross_profit=computed.gross_profit,
            cash_received=cash_received_val,
            change_returned=change_returned_val,
            store_name_snapshot=store.store_name,
            store_owner_snapshot=store.owner_name,
            store_address_snapshot=store.address,
            store_city_snapshot=store.city_state_pin,
            store_phone_snapshot=store.phone,
            store_email_snapshot=store.email,
            store_gstin_snapshot=store.gstin if store.is_gst_registered else None,
            store_gst_registered_snapshot=bool(store.is_gst_registered),
            invoice_footer_snapshot=store.invoice_footer,
            return_policy_snapshot=store.return_policy,
            store_logo_snapshot=store.logo_data_url,
            currency_symbol_snapshot=store.currency_symbol,
            is_demo=is_demo_flag,
            created_at=now,
            items=sale_items,
        )
        tx_db.add(sale)
        tx_db.flush()

        for product, prev_stock, qty_change, new_stock in movement_records:
            tx_db.add(
                StockMovement(
                    product_id=product.id,
                    actor_id=actor.id,
                    sale_id=sale.id,
                    movement_type="SALE",
                    previous_quantity=prev_stock,
                    quantity_change=qty_change,
                    new_quantity=new_stock,
                    reason=f"POS sale {sale.invoice_number}",
                    is_demo=is_demo_flag,
                    created_at=now,
                )
            )

        return sale.id, include_profit

    try:
        sale_id, include_profit = run_in_write_transaction(db, _op)
    except IntegrityError as exc:
        if idempotency_key is not None:
            existing_sale = db.scalar(
                select(Sale)
                .options(joinedload(Sale.items), joinedload(Sale.cashier))
                .where(Sale.idempotency_key == idempotency_key)
            )
            if existing_sale is not None:
                role = claims.role if claims is not None else (cashier.role if cashier is not None else "employee")
                return to_sale_read(existing_sale, include_profit=role == "admin")
        raise ApiError(409, "Checkout could not be completed due to a data conflict.", "CHECKOUT_CONFLICT") from exc

    created = db.scalar(
        select(Sale)
        .options(joinedload(Sale.items), joinedload(Sale.cashier))
        .where(Sale.id == sale_id)
    )
    assert created is not None
    return to_sale_read(created, include_profit=include_profit)


def _range_cutoff(range_key: str) -> datetime | None:
    if range_key == "all":
        return None
    days_map = {"7d": 7, "30d": 30, "90d": 90}
    days = days_map.get(range_key, 90)
    now = datetime.now(timezone.utc)
    start = now - timedelta(days=days - 1)
    return start.replace(hour=0, minute=0, second=0, microsecond=0)


def list_sales(
    db: Session,
    *,
    q: str | None = None,
    payment_method: str | None = None,
    range_key: str = "90d",
    exclude_demo: bool = False,
    include_profit: bool = True,
) -> list[SaleRead]:
    stmt = select(Sale).options(joinedload(Sale.items), joinedload(Sale.cashier))

    if exclude_demo:
        stmt = stmt.where(Sale.is_demo.is_(False), Sale.bill_type != "LEGACY_DEMO")

    cutoff = _range_cutoff(range_key)
    if cutoff is not None:
        stmt = stmt.where(Sale.created_at >= cutoff)

    if payment_method and payment_method != "all":
        stmt = stmt.where(Sale.payment_method == payment_method)

    if q and q.strip():
        pattern = f"%{q.strip()}%"
        matching_sale_ids = select(SaleItem.sale_id).where(SaleItem.product_name_snapshot.ilike(pattern))
        stmt = stmt.where(
            or_(
                Sale.invoice_number.ilike(pattern),
                Sale.customer_name.ilike(pattern),
                Sale.customer_phone.ilike(pattern),
                Sale.id.in_(matching_sale_ids),
            )
        )

    stmt = stmt.order_by(Sale.created_at.desc())
    sales = db.scalars(stmt).unique().all()
    return [to_sale_read(s, include_profit=include_profit) for s in sales]


def get_sale_or_404(db: Session, sale_id: uuid.UUID, *, include_profit: bool = True) -> SaleRead:
    stmt = select(Sale).options(joinedload(Sale.items), joinedload(Sale.cashier)).where(Sale.id == sale_id)
    sale = db.scalar(stmt)
    if sale is None:
        raise ApiError(404, "Sale transaction not found.", "TRANSACTION_NOT_FOUND")
    return to_sale_read(sale, include_profit=include_profit)


def get_sale_by_invoice_or_404(db: Session, invoice_number: str) -> Sale:
    cleaned = invoice_number.strip()
    stmt = (
        select(Sale)
        .options(joinedload(Sale.items), joinedload(Sale.cashier))
        .where(func.upper(Sale.invoice_number) == cleaned.upper())
    )
    sale = db.scalar(stmt)
    if sale is None:
        raise ApiError(404, f'Invoice "{cleaned}" not found.', "TRANSACTION_NOT_FOUND")
    return sale

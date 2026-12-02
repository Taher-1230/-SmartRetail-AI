import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, selectinload

from app.config import get_settings
from app.models.product import Product
from app.models.sale import Sale, SaleItem
from app.models.stock_movement import StockMovement
from app.models.user import User
from app.schemas.sale import SaleCreateRequest, SaleItemRead, SaleRead
from app.utils.errors import ApiError

TWO_PLACES = Decimal("0.01")


def _quantize(value: Decimal) -> Decimal:
    return value.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def to_sale_read(sale: Sale) -> SaleRead:
    return SaleRead(
        id=sale.id,
        invoice_number=sale.invoice_number,
        created_at=sale.created_at,
        customer_name=sale.customer_name,
        customer_phone=sale.customer_phone,
        payment_method=sale.payment_method,  # type: ignore[arg-type]
        items=[
            SaleItemRead(
                id=item.id,
                product_id=item.product_id,
                product_name=item.product_name_snapshot,
                sku=item.sku_snapshot,
                category=item.category_name_snapshot,
                quantity=item.quantity,
                unit_cost=item.unit_purchase_cost,
                unit_price=item.unit_selling_price,
                discount_amount=item.discount_amount,
                line_total=item.line_total,
            )
            for item in sale.items
        ],
        subtotal=sale.subtotal,
        discount_total=sale.discount_total,
        tax_amount=sale.tax_amount,
        total_amount=sale.total_amount,
        gross_profit=sale.gross_profit,
        cashier_name=sale.cashier.name if sale.cashier else "Staff",
        is_demo=sale.is_demo,
    )


def _generate_invoice_number(db: Session, now: datetime) -> str:
    date_part = now.strftime("%Y%m%d")
    prefix = f"INV-{date_part}-"
    existing_count = db.scalar(
        select(func.count(Sale.id)).where(Sale.invoice_number.like(f"{prefix}%"))
    ) or 0
    seq = int(existing_count) + 1
    candidate = f"{prefix}{seq:04d}"
    while db.scalar(select(Sale.id).where(Sale.invoice_number == candidate)) is not None:
        seq += 1
        candidate = f"{prefix}{seq:04d}"
    return candidate


def create_sale_checkout(
    db: Session,
    payload: SaleCreateRequest,
    cashier: User,
    *,
    header_idempotency_key: str | None = None,
) -> SaleRead:
    idempotency_key = (header_idempotency_key or payload.idempotency_key or "").strip() or None

    # Idempotency check: return previously committed sale for duplicate submission
    if idempotency_key is not None:
        existing_sale = db.scalar(
            select(Sale)
            .options(joinedload(Sale.items), joinedload(Sale.cashier))
            .where(Sale.idempotency_key == idempotency_key)
        )
        if existing_sale is not None:
            return to_sale_read(existing_sale)

    # Aggregate requested quantities per product in deterministic order to avoid deadlocks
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

    try:
        stmt = (
            select(Product)
            .options(selectinload(Product.category))
            .where(Product.id.in_(sorted_product_ids))
            .order_by(Product.id)
        )
        if db.get_bind().dialect.name == "postgresql":
            stmt = stmt.with_for_update(of=Product)

        locked_products = db.scalars(stmt).all()
        product_map = {prod.id: prod for prod in locked_products}

        if len(product_map) != len(sorted_product_ids):
            missing = next(pid for pid in sorted_product_ids if pid not in product_map)
            raise ApiError(404, f"Product {missing} not found.", "PRODUCT_NOT_FOUND")

        settings = get_settings()
        gst_rate = Decimal(str(settings.default_gst_rate_percent))

        subtotal = Decimal("0.00")
        item_discount_sum = Decimal("0.00")
        total_cost = Decimal("0.00")
        sale_items: list[SaleItem] = []
        movement_records: list[tuple[Product, int, int, int]] = []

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

            # Server-authoritative prices and line calculations
            gross_line = _quantize(product.selling_price * qty)
            item_discount = _quantize((gross_line * discount_pct) / Decimal("100"))
            line_total = gross_line - item_discount

            subtotal += gross_line
            item_discount_sum += item_discount
            total_cost += _quantize(product.purchase_price * qty)

            prev_stock = product.stock_quantity
            new_stock = prev_stock - qty
            product.stock_quantity = new_stock

            sale_items.append(
                SaleItem(
                    product_id=product.id,
                    product_name_snapshot=product.name,
                    sku_snapshot=product.sku,
                    category_name_snapshot=product.category.name if product.category else "",
                    quantity=qty,
                    unit_purchase_cost=product.purchase_price,
                    unit_selling_price=product.selling_price,
                    discount_amount=item_discount,
                    line_total=line_total,
                )
            )
            movement_records.append((product, prev_stock, -qty, new_stock))

        max_extra_discount = max(Decimal("0.00"), subtotal - item_discount_sum)
        extra_discount = _quantize(payload.extra_discount_amount)
        if extra_discount > max_extra_discount:
            raise ApiError(
                400,
                f"Bill discount ({extra_discount}) exceeds remaining payable subtotal ({max_extra_discount}).",
                "EXCESSIVE_DISCOUNT",
            )

        discount_total = item_discount_sum + extra_discount
        net_before_tax = max(Decimal("0.00"), subtotal - discount_total)
        tax_amount = _quantize((net_before_tax * gst_rate) / Decimal("100"))
        total_amount = net_before_tax + tax_amount
        gross_profit = net_before_tax - total_cost

        now = datetime.now(timezone.utc)
        sale = Sale(
            invoice_number=_generate_invoice_number(db, now),
            idempotency_key=idempotency_key,
            cashier_id=cashier.id,
            customer_name=payload.customer_name,
            customer_phone=payload.customer_phone,
            payment_method=payload.payment_method,
            subtotal=subtotal,
            discount_total=discount_total,
            tax_amount=tax_amount,
            total_amount=total_amount,
            gross_profit=gross_profit,
            is_demo=False,
            created_at=now,
            items=sale_items,
        )
        db.add(sale)
        db.flush()

        for product, prev_stock, qty_change, new_stock in movement_records:
            db.add(
                StockMovement(
                    product_id=product.id,
                    actor_id=cashier.id,
                    sale_id=sale.id,
                    movement_type="SALE",
                    previous_quantity=prev_stock,
                    quantity_change=qty_change,
                    new_quantity=new_stock,
                    reason=f"POS sale {sale.invoice_number}",
                    is_demo=False,
                    created_at=now,
                )
            )

        db.commit()
    except ApiError:
        db.rollback()
        raise
    except IntegrityError as exc:
        db.rollback()
        # Handle concurrent idempotent request race cleanly
        if idempotency_key is not None:
            existing_sale = db.scalar(
                select(Sale)
                .options(joinedload(Sale.items), joinedload(Sale.cashier))
                .where(Sale.idempotency_key == idempotency_key)
            )
            if existing_sale is not None:
                return to_sale_read(existing_sale)
        raise ApiError(409, "Checkout could not be completed due to a data conflict.", "CHECKOUT_CONFLICT") from exc
    except Exception:
        db.rollback()
        raise

    created = db.scalar(
        select(Sale)
        .options(joinedload(Sale.items), joinedload(Sale.cashier))
        .where(Sale.id == sale.id)
    )
    assert created is not None
    return to_sale_read(created)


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
) -> list[SaleRead]:
    stmt = select(Sale).options(joinedload(Sale.items), joinedload(Sale.cashier))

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
                Sale.id.in_(matching_sale_ids),
            )
        )

    stmt = stmt.order_by(Sale.created_at.desc())
    sales = db.scalars(stmt).unique().all()
    return [to_sale_read(s) for s in sales]


def get_sale_or_404(db: Session, sale_id: uuid.UUID) -> SaleRead:
    stmt = select(Sale).options(joinedload(Sale.items), joinedload(Sale.cashier)).where(Sale.id == sale_id)
    sale = db.scalar(stmt)
    if sale is None:
        raise ApiError(404, "Sale transaction not found.", "TRANSACTION_NOT_FOUND")
    return to_sale_read(sale)

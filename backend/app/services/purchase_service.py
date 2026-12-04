"""Supplier purchase creation & atomic stock + 4-decimal Weighted Average Cost updates.

Acquisition cost policy:
- PurchaseItem.unit_purchase_cost records the base unit acquisition cost (excluding recoverable
  input GST tracked separately in tax_amount; unregistered shops enter inclusive unit cost with
  0% tax rate).
- Product.purchase_price_exact stores 4-decimal sub-paise WAC (0.0001 INR) to reduce sequential
  rounding drift across repeated small restocks, while Product.purchase_price holds the 2-decimal
  paise-rounded value for below-cost selling checks and immutable sale COGS snapshots. Note that
  fixed 4-decimal rounding minimizes rather than eliminates arbitrary rational cumulative drift.
"""
import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.database import run_in_write_transaction
from app.dependencies.auth import revalidate_actor
from app.models.product import Product
from app.models.purchase import Purchase, PurchaseItem
from app.models.stock_movement import StockMovement
from app.models.supplier import Supplier
from app.models.user import User
from app.schemas.purchase import PurchaseCreateRequest, PurchaseItemRead, PurchaseRead
from app.services import counter_service
from app.utils.errors import ApiError
from app.utils.money import q2, q4
from app.utils.security import TokenClaims


def to_purchase_read(purchase: Purchase) -> PurchaseRead:
    return PurchaseRead(
        id=purchase.id,
        purchase_ref=purchase.purchase_ref,
        supplier_id=purchase.supplier_id,
        supplier_name=purchase.supplier.name if purchase.supplier else "",
        supplier_invoice_number=purchase.supplier_invoice_number,
        purchase_date=purchase.purchase_date,
        status=purchase.status,  # type: ignore[arg-type]
        subtotal=purchase.subtotal,
        tax_amount=purchase.tax_amount,
        total_amount=purchase.total_amount,
        notes=purchase.notes,
        created_by_name=purchase.created_by.name if purchase.created_by else "Admin",
        confirmed_by_name=purchase.confirmed_by.name if purchase.confirmed_by else None,
        confirmed_at=purchase.confirmed_at,
        created_at=purchase.created_at,
        items=[
            PurchaseItemRead(
                id=item.id,
                product_id=item.product_id,
                product_name=item.product.name if item.product else "",
                sku=item.product.sku if item.product else "",
                quantity_received=item.quantity_received,
                unit_purchase_cost=item.unit_purchase_cost,
                tax_rate=item.tax_rate,
                tax_amount=item.tax_amount,
                line_total=item.line_total,
            )
            for item in purchase.items
        ],
    )


def list_purchases(db: Session, *, supplier_id: uuid.UUID | None = None) -> list[PurchaseRead]:
    stmt = (
        select(Purchase)
        .options(
            joinedload(Purchase.supplier),
            joinedload(Purchase.created_by),
            joinedload(Purchase.confirmed_by),
            joinedload(Purchase.items).joinedload(PurchaseItem.product),
        )
        .order_by(Purchase.created_at.desc())
    )
    if supplier_id is not None:
        stmt = stmt.where(Purchase.supplier_id == supplier_id)
    rows = db.scalars(stmt).unique().all()
    return [to_purchase_read(p) for p in rows]


def _apply_confirmation_locked(db: Session, purchase: Purchase, admin: User) -> None:
    """Atomically confirm a DRAFT purchase: lock products in UUID order, increase stock, compute WAC."""
    if purchase.status == "CONFIRMED":
        raise ApiError(
            409,
            f'Purchase "{purchase.purchase_ref}" is already confirmed and cannot be applied twice.',
            "ALREADY_CONFIRMED",
        )

    agg: dict[uuid.UUID, tuple[int, Decimal]] = {}
    for item in purchase.items:
        prev_qty, _ = agg.get(item.product_id, (0, item.unit_purchase_cost))
        total_qty = prev_qty + item.quantity_received
        if prev_qty > 0:
            prev_cost_exact = agg[item.product_id][1]
            blended_exact = q4(
                ((prev_cost_exact * prev_qty) + (q4(item.unit_purchase_cost) * item.quantity_received))
                / Decimal(total_qty)
            )
        else:
            blended_exact = q4(item.unit_purchase_cost)
        agg[item.product_id] = (total_qty, blended_exact)

    sorted_pids = sorted(agg.keys(), key=str)
    stmt = (
        select(Product)
        .where(Product.id.in_(sorted_pids))
        .order_by(Product.id)
        .execution_options(populate_existing=True)
    )
    if db.get_bind().dialect.name == "postgresql":
        stmt = stmt.with_for_update(of=Product)
    locked_products = db.scalars(stmt).all()
    prod_map = {p.id: p for p in locked_products}

    now = datetime.now(timezone.utc)
    for pid in sorted_pids:
        prod = prod_map.get(pid)
        if prod is None:
            raise ApiError(404, f"Product {pid} not found.", "PRODUCT_NOT_FOUND")
        qty_received, unit_cost_exact = agg[pid]
        old_qty = prod.stock_quantity
        old_cost_exact = (
            prod.purchase_price_exact
            if prod.purchase_price_exact is not None
            else q4(prod.purchase_price)
        )

        # 4-decimal sub-paise Weighted Average Cost; leaves historical sale_items cost snapshots immutable
        if old_qty == 0:
            new_wac_exact = q4(unit_cost_exact)
        else:
            new_wac_exact = q4(
                ((old_cost_exact * old_qty) + (unit_cost_exact * qty_received))
                / Decimal(old_qty + qty_received)
            )
        new_wac = q2(new_wac_exact)

        if new_wac > prod.selling_price:
            raise ApiError(
                409,
                f'Receiving "{prod.name}" results in weighted average cost ₹{new_wac} exceeding '
                f'current selling price ₹{prod.selling_price}. Update selling price first.',
                "BELOW_COST_SELLING",
            )

        prod.purchase_price_exact = new_wac_exact
        prod.purchase_price = new_wac
        prod.stock_quantity = old_qty + qty_received

        db.add(
            StockMovement(
                product_id=prod.id,
                actor_id=admin.id,
                purchase_id=purchase.id,
                movement_type="PURCHASE",
                previous_quantity=old_qty,
                quantity_change=qty_received,
                new_quantity=prod.stock_quantity,
                unit_cost_snapshot=q2(unit_cost_exact),
                reason=f"Purchase {purchase.purchase_ref}"
                + (f" ({purchase.supplier_invoice_number})" if purchase.supplier_invoice_number else ""),
                is_demo=False,
                created_at=now,
            )
        )

    purchase.status = "CONFIRMED"
    purchase.confirmed_by_id = admin.id
    purchase.confirmed_at = now


def create_purchase(
    db: Session,
    payload: PurchaseCreateRequest,
    admin: User | None = None,
    *,
    claims: TokenClaims | None = None,
) -> PurchaseRead:
    def _op(tx_db: Session) -> uuid.UUID:
        actor = revalidate_actor(tx_db, claims=claims, actor=admin, require_admin=True)

        supplier = tx_db.get(Supplier, payload.supplier_id)
        if supplier is None or not supplier.is_active:
            raise ApiError(404, "Active supplier not found.", "SUPPLIER_NOT_FOUND")

        if payload.supplier_invoice_number:
            dup_inv = tx_db.scalar(
                select(Purchase.id).where(
                    Purchase.supplier_id == supplier.id,
                    func.lower(Purchase.supplier_invoice_number)
                    == payload.supplier_invoice_number.lower(),
                )
            )
            if dup_inv is not None:
                raise ApiError(
                    409,
                    f'Supplier invoice "{payload.supplier_invoice_number}" is already recorded for {supplier.name}.',
                    "DUPLICATE_PURCHASE_INVOICE",
                )

        product_ids = list({item.product_id for item in payload.items})
        products = tx_db.scalars(select(Product).where(Product.id.in_(product_ids))).all()
        prod_map = {p.id: p for p in products}
        if len(prod_map) != len(product_ids):
            raise ApiError(404, "One or more products not found.", "PRODUCT_NOT_FOUND")

        now = datetime.now(timezone.utc)
        purchase_ref = counter_service.next_dated_document_ref(
            tx_db,
            prefix="PUR",
            model_cls=Purchase,
            column_attr=Purchase.purchase_ref,
            now=now,
        )

        subtotal = Decimal("0.00")
        tax_total = Decimal("0.00")
        po_items: list[PurchaseItem] = []

        for item in payload.items:
            line_base = q2(item.unit_purchase_cost * item.quantity_received)
            line_tax = q2((line_base * item.tax_rate) / Decimal("100"))
            line_total = line_base + line_tax
            subtotal += line_base
            tax_total += line_tax
            po_items.append(
                PurchaseItem(
                    product_id=item.product_id,
                    quantity_received=item.quantity_received,
                    unit_purchase_cost=q2(item.unit_purchase_cost),
                    tax_rate=item.tax_rate,
                    tax_amount=line_tax,
                    line_total=line_total,
                )
            )

        purchase = Purchase(
            purchase_ref=purchase_ref,
            supplier_id=supplier.id,
            supplier_invoice_number=payload.supplier_invoice_number,
            purchase_date=payload.purchase_date,
            status="DRAFT",
            subtotal=subtotal,
            tax_amount=tax_total,
            total_amount=subtotal + tax_total,
            notes=payload.notes,
            created_by_id=actor.id,
            items=po_items,
        )
        tx_db.add(purchase)
        tx_db.flush()

        if payload.confirm_immediately:
            _apply_confirmation_locked(tx_db, purchase, actor)

        return purchase.id

    try:
        purchase_id = run_in_write_transaction(db, _op)
    except IntegrityError as exc:
        raise ApiError(
            409,
            "Duplicate purchase reference or supplier invoice.",
            "PURCHASE_CONFLICT",
        ) from exc

    return get_purchase_or_404(db, purchase_id)


def confirm_purchase(
    db: Session,
    purchase_id: uuid.UUID,
    admin: User | None = None,
    *,
    claims: TokenClaims | None = None,
) -> PurchaseRead:
    def _op(tx_db: Session) -> None:
        actor = revalidate_actor(tx_db, claims=claims, actor=admin, require_admin=True)
        stmt = (
            select(Purchase)
            .options(joinedload(Purchase.items))
            .where(Purchase.id == purchase_id)
            .execution_options(populate_existing=True)
        )
        if tx_db.get_bind().dialect.name == "postgresql":
            stmt = stmt.with_for_update(of=Purchase)
        purchase = tx_db.scalar(stmt)
        if purchase is None:
            raise ApiError(404, "Purchase order not found.", "PURCHASE_NOT_FOUND")

        _apply_confirmation_locked(tx_db, purchase, actor)

    run_in_write_transaction(db, _op)
    return get_purchase_or_404(db, purchase_id)


def get_purchase_or_404(db: Session, purchase_id: uuid.UUID) -> PurchaseRead:
    stmt = (
        select(Purchase)
        .options(
            joinedload(Purchase.supplier),
            joinedload(Purchase.created_by),
            joinedload(Purchase.confirmed_by),
            joinedload(Purchase.items).joinedload(PurchaseItem.product),
        )
        .where(Purchase.id == purchase_id)
    )
    row = db.scalar(stmt)
    if row is None:
        raise ApiError(404, "Purchase order not found.", "PURCHASE_NOT_FOUND")
    return to_purchase_read(row)

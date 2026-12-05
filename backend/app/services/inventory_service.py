import uuid
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.database import run_in_write_transaction
from app.dependencies.auth import revalidate_actor
from app.models.product import Product
from app.models.stock_movement import StockMovement
from app.models.user import User
from app.schemas.inventory import (
    InventoryAdjustRequest,
    InventoryAdjustResponse,
    InventoryOverviewResponse,
    InventorySummaryRead,
    StockMovementRead,
)
from app.schemas.product import ProductRead
from app.services.order_service import reserved_quantities
from app.services.product_service import to_product_read
from app.utils.errors import ApiError
from app.utils.money import q2
from app.utils.security import TokenClaims


def get_inventory_overview(
    db: Session, *, include_cost: bool = True, exclude_demo: bool = False, include_inactive: bool = False,
) -> InventoryOverviewResponse:
    stmt = (
        select(Product)
        .options(joinedload(Product.category))
        .order_by(Product.stock_quantity.asc(), Product.name.asc())
    )
    if not include_inactive:
        stmt = stmt.where(Product.is_active.is_(True))
    if exclude_demo:
        stmt = stmt.where(Product.is_demo.is_(False))
    products = db.scalars(stmt).unique().all()
    reserved = reserved_quantities(db) if products else {}

    total_units = 0
    cost_value = Decimal("0.00")
    retail_value = Decimal("0.00")
    low_stock_count = 0
    out_of_stock_count = 0
    healthy_stock_count = 0

    items: list[ProductRead] = []
    for prod in products:
        total_units += prod.stock_quantity
        cost_value += (prod.purchase_price_exact or prod.purchase_price) * prod.stock_quantity
        retail_value += prod.selling_price * prod.stock_quantity
        if prod.stock_quantity == 0:
            out_of_stock_count += 1
        elif prod.stock_quantity <= prod.reorder_threshold:
            low_stock_count += 1
        else:
            healthy_stock_count += 1
        items.append(to_product_read(
            prod, include_cost=include_cost, available=prod.stock_quantity - reserved.get(prod.id, 0),
        ))

    return InventoryOverviewResponse(
        summary=InventorySummaryRead(
            total_units=total_units,
            cost_value=q2(cost_value) if include_cost else None,
            retail_value=retail_value,
            low_stock_count=low_stock_count,
            out_of_stock_count=out_of_stock_count,
            healthy_stock_count=healthy_stock_count,
        ),
        items=items,
    )


def get_low_stock_products(db: Session, *, include_cost: bool = True) -> list[ProductRead]:
    stmt = (
        select(Product)
        .options(joinedload(Product.category))
        .where(
            Product.is_active.is_(True),
            Product.stock_quantity <= Product.reorder_threshold,
        )
        .order_by(Product.stock_quantity.asc(), Product.name.asc())
    )
    products = db.scalars(stmt).unique().all()
    return [to_product_read(p, include_cost=include_cost) for p in products]


def to_movement_read(movement: StockMovement) -> StockMovementRead:
    return StockMovementRead(
        id=movement.id,
        product_id=movement.product_id,
        product_name=movement.product.name if movement.product else "",
        sku=movement.product.sku if movement.product else "",
        actor_id=movement.actor_id,
        adjusted_by=movement.actor.name if movement.actor else "",
        sale_id=movement.sale_id,
        purchase_id=movement.purchase_id,
        return_id=movement.return_id,
        movement_type=movement.movement_type,
        previous_quantity=movement.previous_quantity,
        quantity_change=movement.quantity_change,
        new_quantity=movement.new_quantity,
        unit_cost_snapshot=movement.unit_cost_snapshot,
        reason=movement.reason,
        is_demo=movement.is_demo,
        created_at=movement.created_at,
    )


def list_movements(
    db: Session,
    limit: int = 100,
    *,
    include_cost: bool = True,
    movement_type: str | None = None,
) -> list[StockMovementRead]:
    stmt = (
        select(StockMovement)
        .options(joinedload(StockMovement.product), joinedload(StockMovement.actor))
        .order_by(StockMovement.created_at.desc())
        .limit(limit)
    )
    if movement_type and movement_type != "all":
        stmt = stmt.where(StockMovement.movement_type == movement_type)
    rows = db.scalars(stmt).unique().all()
    items = [to_movement_read(row) for row in rows]
    if not include_cost:
        for item in items:
            item.unit_cost_snapshot = None
    return items


def adjust_stock(
    db: Session,
    payload: InventoryAdjustRequest,
    actor: User | None = None,
    *,
    claims: TokenClaims | None = None,
) -> InventoryAdjustResponse:
    def _op(tx_db: Session) -> tuple[uuid.UUID, uuid.UUID, bool]:
        user = revalidate_actor(tx_db, claims=claims, actor=actor, require_admin=False)
        include_cost = user.role == "admin"

        stmt = (
            select(Product)
            .options(selectinload(Product.category))
            .where(Product.id == payload.product_id)
            .execution_options(populate_existing=True)
        )
        if tx_db.get_bind().dialect.name == "postgresql":
            stmt = stmt.with_for_update(of=Product)

        product = tx_db.scalar(stmt)
        if product is None or not product.is_active:
            raise ApiError(404, "Active product not found.", "PRODUCT_NOT_FOUND")

        previous_qty = product.stock_quantity
        new_qty = previous_qty + payload.quantity_change
        if new_qty < 0:
            raise ApiError(
                409,
                f"Adjustment rejected: stock cannot become negative (available: {previous_qty}).",
                "NEGATIVE_STOCK",
            )

        reserved = reserved_quantities(tx_db, [product.id]).get(product.id, 0)
        if new_qty < reserved:
            raise ApiError(409, "The adjustment would remove stock reserved for confirmed orders.", "RESERVED_STOCK")
        movement_type = payload.movement_type or ("RESTOCK" if payload.quantity_change > 0 else "ADJUSTMENT")
        product.stock_quantity = new_qty

        movement = StockMovement(
            product_id=product.id,
            actor_id=user.id,
            sale_id=None,
            movement_type=movement_type,
            previous_quantity=previous_qty,
            quantity_change=payload.quantity_change,
            new_quantity=new_qty,
            reason=payload.reason,
            is_demo=False,
        )
        tx_db.add(movement)
        tx_db.flush()
        return product.id, movement.id, include_cost

    prod_id, mov_id, include_cost = run_in_write_transaction(db, _op)

    refreshed_prod = db.scalar(
        select(Product).options(joinedload(Product.category)).where(Product.id == prod_id)
    )
    refreshed_mov = db.scalar(
        select(StockMovement)
        .options(joinedload(StockMovement.product), joinedload(StockMovement.actor))
        .where(StockMovement.id == mov_id)
    )
    assert refreshed_prod is not None and refreshed_mov is not None
    mov_read = to_movement_read(refreshed_mov)
    if not include_cost:
        mov_read.unit_cost_snapshot = None
    return InventoryAdjustResponse(
        product=to_product_read(refreshed_prod, include_cost=include_cost),
        adjustment=mov_read,
    )

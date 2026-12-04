import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.database import run_in_write_transaction
from app.dependencies.auth import revalidate_actor
from app.models.product import Product
from app.models.sale import Sale, SaleItem
from app.models.sales_return import ReturnItem, SalesReturn
from app.models.stock_movement import StockMovement
from app.models.user import User
from app.schemas.sales_return import (
    ReturnableSaleItemRead,
    ReturnableSaleLookupRead,
    ReturnItemRead,
    SalesReturnCreateRequest,
    SalesReturnRead,
)
from app.services import counter_service, sale_service
from app.utils.errors import ApiError
from app.utils.money import q2, raw_sum_money, sum_money_to_decimal
from app.utils.security import TokenClaims


def to_return_read(ret: SalesReturn, *, include_profit: bool = True) -> SalesReturnRead:
    return SalesReturnRead(
        id=ret.id,
        return_number=ret.return_number,
        sale_id=ret.sale_id,
        invoice_number=ret.sale.invoice_number if ret.sale else "",
        processed_by_name=ret.processed_by.name if ret.processed_by else "Admin",
        refund_method=ret.refund_method,  # type: ignore[arg-type]
        reason=ret.reason,
        subtotal_refund=ret.subtotal_refund,
        tax_refund=ret.tax_refund,
        total_refund=ret.total_refund,
        profit_reversal=ret.profit_reversal if include_profit else None,
        created_at=ret.created_at,
        items=[
            ReturnItemRead(
                id=ri.id,
                sale_item_id=ri.sale_item_id,
                product_id=ri.product_id,
                product_name=ri.sale_item.product_name_snapshot if ri.sale_item else "",
                sku=ri.sale_item.sku_snapshot if ri.sale_item else "",
                quantity=ri.quantity,
                condition=ri.condition,  # type: ignore[arg-type]
                net_refund_amount=ri.net_refund_amount,
                tax_refund_amount=ri.tax_refund_amount,
                line_refund_total=ri.line_refund_total,
            )
            for ri in ret.items
        ],
    )


def _already_returned_by_sale_item(
    db: Session, sale_item_ids: list[uuid.UUID]
) -> dict[uuid.UUID, tuple[int, Decimal, Decimal]]:
    if not sale_item_ids:
        return {}
    dialect = db.get_bind().dialect.name
    rows = db.execute(
        select(
            ReturnItem.sale_item_id,
            func.coalesce(func.sum(ReturnItem.quantity), 0),
            raw_sum_money(ReturnItem.net_refund_amount, dialect),
            raw_sum_money(ReturnItem.tax_refund_amount, dialect),
        )
        .where(ReturnItem.sale_item_id.in_(sale_item_ids))
        .group_by(ReturnItem.sale_item_id)
    ).all()
    return {
        sid: (
            int(qty),
            sum_money_to_decimal(dialect, net_raw),
            sum_money_to_decimal(dialect, tax_raw),
        )
        for sid, qty, net_raw, tax_raw in rows
    }


def lookup_sale_for_return(db: Session, invoice_number: str) -> ReturnableSaleLookupRead:
    sale = sale_service.get_sale_by_invoice_or_404(db, invoice_number)
    prior = _already_returned_by_sale_item(db, [i.id for i in sale.items])
    items: list[ReturnableSaleItemRead] = []
    for si in sale.items:
        returned_qty = prior.get(si.id, (0, Decimal("0.00"), Decimal("0.00")))[0]
        remaining = max(0, si.quantity - returned_qty)
        items.append(
            ReturnableSaleItemRead(
                sale_item_id=si.id,
                product_id=si.product_id,
                product_name=si.product_name_snapshot,
                sku=si.sku_snapshot,
                original_quantity=si.quantity,
                already_returned_quantity=returned_qty,
                remaining_returnable_quantity=remaining,
                unit_price=si.unit_selling_price,
                line_total=si.line_total,
            )
        )
    return ReturnableSaleLookupRead(
        sale_id=sale.id,
        invoice_number=sale.invoice_number,
        customer_name=sale.customer_name,
        payment_method=sale.payment_method,  # type: ignore[arg-type]
        total_amount=sale.total_amount,
        created_at=sale.created_at,
        items=items,
    )


def create_sales_return(
    db: Session,
    payload: SalesReturnCreateRequest,
    admin: User | None = None,
    *,
    claims: TokenClaims | None = None,
    header_idempotency_key: str | None = None,
) -> SalesReturnRead:
    idem = (header_idempotency_key or payload.idempotency_key or "").strip() or None

    total_qty_by_sale_item: dict[uuid.UUID, int] = {}
    for entry in payload.items:
        total_qty_by_sale_item[entry.sale_item_id] = (
            total_qty_by_sale_item.get(entry.sale_item_id, 0) + entry.quantity
        )

    def _op(tx_db: Session) -> uuid.UUID:
        actor = revalidate_actor(tx_db, claims=claims, actor=admin, require_admin=True)

        if idem is not None:
            existing = tx_db.scalar(
                select(SalesReturn)
                .options(
                    joinedload(SalesReturn.sale),
                    joinedload(SalesReturn.processed_by),
                    joinedload(SalesReturn.items).joinedload(ReturnItem.sale_item),
                )
                .where(SalesReturn.idempotency_key == idem)
            )
            if existing is not None:
                return existing.id

        # Lock parent Sale first (FOR UPDATE on PG; BEGIN IMMEDIATE on SQLite)
        sale_stmt = (
            select(Sale)
            .where(Sale.id == payload.sale_id)
            .execution_options(populate_existing=True)
        )
        if tx_db.get_bind().dialect.name == "postgresql":
            sale_stmt = sale_stmt.with_for_update(of=Sale)
        sale = tx_db.scalar(sale_stmt)
        if sale is None:
            raise ApiError(404, "Original sale transaction not found.", "TRANSACTION_NOT_FOUND")

        sale_items = tx_db.scalars(select(SaleItem).where(SaleItem.sale_id == sale.id)).all()
        si_map = {si.id: si for si in sale_items}

        for req_si_id in total_qty_by_sale_item:
            if req_si_id not in si_map:
                raise ApiError(
                    404,
                    f"Sale item {req_si_id} does not belong to this invoice.",
                    "SALE_ITEM_NOT_FOUND",
                )

        prior_map = _already_returned_by_sale_item(tx_db, list(si_map.keys()))

        sorted_pids = sorted({si_map[e.sale_item_id].product_id for e in payload.items}, key=str)
        prod_stmt = (
            select(Product)
            .where(Product.id.in_(sorted_pids))
            .order_by(Product.id)
            .execution_options(populate_existing=True)
        )
        if tx_db.get_bind().dialect.name == "postgresql":
            prod_stmt = prod_stmt.with_for_update(of=Product)
        prod_map = {p.id: p for p in tx_db.scalars(prod_stmt).all()}

        for req_si_id, total_req_qty in total_qty_by_sale_item.items():
            si = si_map[req_si_id]
            prev_qty = prior_map.get(req_si_id, (0, Decimal("0.00"), Decimal("0.00")))[0]
            remaining = si.quantity - prev_qty
            if total_req_qty > remaining:
                raise ApiError(
                    409,
                    f'Cannot return {total_req_qty} of "{si.product_name_snapshot}": only {remaining} returnable remaining.',
                    "EXCESSIVE_RETURN",
                )

        now = datetime.now(timezone.utc)
        return_number = counter_service.next_dated_document_ref(
            tx_db,
            prefix="RET",
            model_cls=SalesReturn,
            column_attr=SalesReturn.return_number,
            now=now,
        )

        running_qty = {sid: prior_map.get(sid, (0, Decimal("0.00"), Decimal("0.00")))[0] for sid in si_map}
        running_net = {sid: prior_map.get(sid, (0, Decimal("0.00"), Decimal("0.00")))[1] for sid in si_map}
        running_tax = {sid: prior_map.get(sid, (0, Decimal("0.00"), Decimal("0.00")))[2] for sid in si_map}

        ret_items: list[ReturnItem] = []
        movement_specs: list[tuple[Product, int, int, str, int, str]] = []
        subtotal_refund = Decimal("0.00")
        tax_refund = Decimal("0.00")
        profit_reversal_total = Decimal("0.00")

        for entry in payload.items:
            si = si_map[entry.sale_item_id]
            prod = prod_map[si.product_id]

            orig_net = (
                si.taxable_value
                if si.taxable_value is not None
                else max(Decimal("0.00"), si.line_total - si.tax_amount)
            )
            orig_tax = si.tax_amount

            remaining_net = max(Decimal("0.00"), orig_net - running_net[si.id])
            remaining_tax = max(Decimal("0.00"), orig_tax - running_tax[si.id])

            if running_qty[si.id] + entry.quantity == si.quantity:
                net_refund = remaining_net
                tax_refund_line = remaining_tax
            else:
                net_refund = min(remaining_net, q2((orig_net * entry.quantity) / Decimal(si.quantity)))
                tax_refund_line = min(remaining_tax, q2((orig_tax * entry.quantity) / Decimal(si.quantity)))

            running_qty[si.id] += entry.quantity
            running_net[si.id] += net_refund
            running_tax[si.id] += tax_refund_line

            line_refund = net_refund + tax_refund_line
            cost_rev = q2(si.unit_purchase_cost * entry.quantity)
            line_profit_reversal = (
                net_refund - cost_rev if entry.condition == "RESELLABLE" else net_refund
            )

            subtotal_refund += net_refund
            tax_refund += tax_refund_line
            profit_reversal_total += line_profit_reversal

            ret_items.append(
                ReturnItem(
                    sale_item_id=si.id,
                    product_id=prod.id,
                    quantity=entry.quantity,
                    condition=entry.condition,
                    net_refund_amount=net_refund,
                    tax_refund_amount=tax_refund_line,
                    line_refund_total=line_refund,
                    cost_reversal_total=cost_rev,
                )
            )

            if entry.condition == "RESELLABLE":
                prev_stock = prod.stock_quantity
                prod.stock_quantity = prev_stock + entry.quantity
                movement_specs.append(
                    (
                        prod,
                        prev_stock,
                        entry.quantity,
                        "RETURN_RESTOCK",
                        prod.stock_quantity,
                        f"Resellable return {return_number} ({sale.invoice_number}): {payload.reason}",
                    )
                )
            else:
                movement_specs.append(
                    (
                        prod,
                        prod.stock_quantity,
                        0,
                        "RETURN_DAMAGED",
                        prod.stock_quantity,
                        f"Damaged return x{entry.quantity} {return_number} ({sale.invoice_number}): {payload.reason}",
                    )
                )

        # Enforce hard invariant: cumulative refunds across returns for this invoice never exceed total paid
        dialect = tx_db.get_bind().dialect.name
        prior_invoice_refunds_raw = tx_db.scalar(
            select(raw_sum_money(SalesReturn.total_refund, dialect)).where(SalesReturn.sale_id == sale.id)
        )
        prior_invoice_refunds = sum_money_to_decimal(dialect, prior_invoice_refunds_raw)
        if prior_invoice_refunds + subtotal_refund + tax_refund > sale.total_amount:
            raise ApiError(
                409,
                "Cumulative refunds cannot exceed the original invoice paid total.",
                "EXCESSIVE_REFUND",
            )

        sales_return = SalesReturn(
            return_number=return_number,
            sale_id=sale.id,
            processed_by_id=actor.id,
            idempotency_key=idem,
            refund_method=payload.refund_method,
            reason=payload.reason,
            subtotal_refund=subtotal_refund,
            tax_refund=tax_refund,
            total_refund=subtotal_refund + tax_refund,
            profit_reversal=profit_reversal_total,
            created_at=now,
            items=ret_items,
        )
        tx_db.add(sales_return)
        tx_db.flush()

        for prod, prev_qty, qty_delta, mtype, new_qty, reason in movement_specs:
            tx_db.add(
                StockMovement(
                    product_id=prod.id,
                    actor_id=actor.id,
                    sale_id=sale.id,
                    return_id=sales_return.id,
                    movement_type=mtype,
                    previous_quantity=prev_qty,
                    quantity_change=qty_delta,
                    new_quantity=new_qty,
                    reason=reason[:255],
                    is_demo=sale.is_demo,
                    created_at=now,
                )
            )

        return sales_return.id

    try:
        return_id = run_in_write_transaction(db, _op)
    except IntegrityError as exc:
        if idem is not None:
            existing = db.scalar(
                select(SalesReturn)
                .options(
                    joinedload(SalesReturn.sale),
                    joinedload(SalesReturn.processed_by),
                    joinedload(SalesReturn.items).joinedload(ReturnItem.sale_item),
                )
                .where(SalesReturn.idempotency_key == idem)
            )
            if existing is not None:
                return to_return_read(existing, include_profit=True)
        raise ApiError(409, "Return could not be processed due to conflict.", "RETURN_CONFLICT") from exc

    created = db.scalar(
        select(SalesReturn)
        .options(
            joinedload(SalesReturn.sale),
            joinedload(SalesReturn.processed_by),
            joinedload(SalesReturn.items).joinedload(ReturnItem.sale_item),
        )
        .where(SalesReturn.id == return_id)
    )
    assert created is not None
    return to_return_read(created, include_profit=True)


def list_returns(
    db: Session,
    *,
    exclude_demo: bool = False,
    include_profit: bool = True,
) -> list[SalesReturnRead]:
    stmt = (
        select(SalesReturn)
        .options(
            joinedload(SalesReturn.sale),
            joinedload(SalesReturn.processed_by),
            joinedload(SalesReturn.items).joinedload(ReturnItem.sale_item),
        )
        .order_by(SalesReturn.created_at.desc())
    )
    if exclude_demo:
        stmt = stmt.join(Sale, SalesReturn.sale_id == Sale.id).where(
            Sale.is_demo.is_(False), Sale.bill_type != "LEGACY_DEMO"
        )
    rows = db.scalars(stmt).unique().all()
    return [to_return_read(r, include_profit=include_profit) for r in rows]

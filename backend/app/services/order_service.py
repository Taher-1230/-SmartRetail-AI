from dataclasses import asdict, replace
from decimal import Decimal
import json
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.finance import FinancialSettings, Payment
from app.models.order import OrderEvent, OrderItem, OrderTender, RetailOrder
from app.models.product import Product
from app.models.sale import Sale
from app.models.store_setting import StoreSetting
from app.models.user import User
from app.schemas.finance import PaymentRead, TenderInput
from app.schemas.order import (
    OrderAction, OrderAdvanceInput, OrderCancel, OrderCompletion, OrderCreate, OrderEventRead, OrderLineRead, OrderRead, QuoteCustomer,
)
from app.schemas.sale import SaleCreateRequest, SaleItemInput
from app.services import counter_service, journal_service, pricing_service, receivable_service, store_setting_service
from app.services.customer_service import get_customer
from app.utils.business_time import BUSINESS_ZONE, business_date, utc_now
from app.utils.errors import ApiError
from app.utils.money import q2
from app.utils.security import TokenClaims
from app.utils.tax import ComputedSaleTotals, ComputedTaxLine

RESERVED_STATUSES = ("CONFIRMED", "READY")
ZERO = Decimal("0.00")


def reserved_quantities(db: Session, product_ids: list[UUID] | None = None, *, excluding: UUID | None = None) -> dict[UUID, int]:
    if product_ids == []:
        return {}
    conditions = [RetailOrder.status.in_(RESERVED_STATUSES)]
    if product_ids is not None:
        conditions.append(OrderItem.product_id.in_(product_ids))
    if excluding is not None:
        conditions.append(RetailOrder.id != excluding)
    return dict(db.execute(select(OrderItem.product_id, func.sum(OrderItem.quantity)).join(
        RetailOrder, RetailOrder.id == OrderItem.order_id,
    ).where(*conditions).group_by(OrderItem.product_id)).all())


def ensure_available_stock(
    db: Session, items: list[pricing_service.PriceLine], *, excluding: UUID | None = None,
) -> None:
    reserved = reserved_quantities(db, [line.product.id for line in items], excluding=excluding)
    for line in items:
        available = line.product.stock_quantity - reserved.get(line.product.id, 0)
        if line.quantity > available:
            raise ApiError(
                409, f'Insufficient available stock for "{line.product.name}". Requested {line.quantity}, available {available}.',
                "INSUFFICIENT_STOCK",
            )


def get_order(db: Session, order_id: UUID, *, lock: bool = False) -> RetailOrder:
    order = db.get(RetailOrder, order_id, with_for_update=lock, populate_existing=True)
    if order is None:
        raise ApiError(404, "Quotation or order not found.", "ORDER_NOT_FOUND")
    return order


def _payments(db: Session, order_id: UUID) -> list[Payment]:
    return list(db.scalars(select(Payment).join(OrderTender, OrderTender.payment_id == Payment.id).where(
        OrderTender.order_id == order_id,
    ).order_by(Payment.recorded_at, Payment.reference)))


def _net_tenders(tenders: list[Payment]) -> Decimal:
    return sum((payment.amount if payment.direction == "IN" else -payment.amount for payment in tenders), ZERO)


def _append_event(db: Session, order_id: UUID, actor: User, event: str, note: str = "") -> None:
    db.add(OrderEvent(order_id=order_id, actor_id=actor.id, event=event, note=note))


def to_order_read(db: Session, order: RetailOrder, *, include_history: bool = True) -> OrderRead:
    products = {product.id: product for product in db.scalars(
        select(Product).where(Product.id.in_([row.product_id for row in order.items]))
    )}
    reserved = reserved_quantities(db, list(products))
    tenders = _payments(db, order.id)
    advance = _net_tenders(tenders) if order.status != "COMPLETED" else ZERO
    remaining = order.total_amount - advance if order.status != "CANCELLED" else ZERO
    if order.completed_sale_id:
        invoice = db.get(Sale, order.completed_sale_id)
        if invoice:
            remaining = receivable_service.sale_settlement(db, invoice).outstanding or ZERO
    line_reads = []
    for item in order.items:
        stock = products[item.product_id].stock_quantity
        amounts = item.amounts_snapshot
        line_reads.append(OrderLineRead(
            product_id=item.product_id, product_name=item.product_snapshot["name"], sku=item.product_snapshot["sku"],
            quantity=item.quantity, unit_price=item.unit_price, discount=Decimal(amounts["item_discount"]) + Decimal(amounts["extra_discount_allocated"]),
            tax_amount=Decimal(amounts["tax_amount"]), line_total=Decimal(amounts["line_total"]), physical_stock=stock,
            available_to_sell=stock - reserved.get(item.product_id, 0),
        ))
    history = db.scalars(select(OrderEvent).where(OrderEvent.order_id == order.id).order_by(
        OrderEvent.recorded_at, OrderEvent.id,
    )).all() if include_history else []
    return OrderRead(
        id=order.id, quotation_reference=order.quotation_reference, order_reference=order.order_reference,
        status=order.status, customer_id=order.customer_id, customer=QuoteCustomer.model_validate(order.customer_snapshot),
        total_amount=order.total_amount, tax_amount=Decimal(order.totals_snapshot["tax_amount"]),
        valid_through=order.valid_through, delivery_date=order.delivery_date, event_date=order.event_date,
        notes=order.notes, created_at=order.created_at, completed_sale_id=order.completed_sale_id,
        advance_balance=advance, remaining_amount=remaining, items=line_reads,
        payments=[PaymentRead.model_validate(row) for row in tenders] if include_history else [],
        history=[OrderEventRead.model_validate(row) for row in history],
    )


def list_orders(db: Session, status: str | None = None, query: str = "") -> list[OrderRead]:
    stmt = select(RetailOrder).order_by(RetailOrder.created_at.desc(), RetailOrder.id)
    if status:
        stmt = stmt.where(RetailOrder.status == status)
    if query:
        stmt = stmt.where(
            RetailOrder.quotation_reference.icontains(query, autoescape=True)
            | RetailOrder.order_reference.icontains(query, autoescape=True)
            | RetailOrder.customer_snapshot["name"].as_string().icontains(query, autoescape=True)
        )
    return [to_order_read(db, row, include_history=False) for row in db.scalars(stmt.limit(100))]


def _tax_identity(store: StoreSetting) -> dict:
    return {
        "registered": store.is_gst_registered, "gstin": store.gstin if store.is_gst_registered else "",
        "state": store.store_state_code if store.is_gst_registered else "",
    }


def _json_snapshot(data: dict) -> dict:
    return json.loads(json.dumps(data, default=str))


def create_quote(db: Session, payload: OrderCreate, key: str, *, claims: TokenClaims) -> OrderRead:
    from app.services.sale_service import load_priced_lines

    def create(tx: Session, actor: User, settings: FinancialSettings) -> UUID:
        if payload.valid_through < business_date():
            raise ApiError(422, "Quotation validity cannot end in the past.", "QUOTATION_EXPIRED")
        if payload.delivery_date and payload.delivery_date < business_date():
            raise ApiError(422, "Delivery cannot be dated in the past.", "INVALID_DELIVERY_DATE")
        if payload.event_date and payload.delivery_date and payload.delivery_date > payload.event_date:
            raise ApiError(422, "Delivery date must be on or before the event date.", "INVALID_EVENT_DATE")
        customer = get_customer(tx, payload.customer_id, active_only=True)
        store = store_setting_service.get_or_create_store_setting(tx)
        sale_terms = SaleCreateRequest.model_validate(payload.model_dump())
        items = load_priced_lines(tx, sale_terms, lock=True)
        totals, prices, _below_cost = pricing_service.compute_pricing(tx, sale_terms, items, customer, store, actor, settings)

        order_id = uuid4()
        order = RetailOrder(
            id=order_id, quotation_reference=counter_service.next_dated_document_ref(
                tx, prefix="QUO", model_cls=RetailOrder, column_attr=RetailOrder.quotation_reference,
                now=utc_now().astimezone(BUSINESS_ZONE),
            ),
            customer_id=customer.id, customer_snapshot=QuoteCustomer.model_validate(customer).model_dump(mode="json"),
            tax_snapshot={
                **_tax_identity(store), "tax_supply_type": payload.tax_supply_type, "store_mode": store.tax_pricing_mode,
                "discount_mode": payload.discount_mode, "extra_discount_input": str(payload.extra_discount_amount),
            },
            totals_snapshot=_json_snapshot({key: value for key, value in asdict(totals).items() if key != "lines"}),
            total_amount=totals.total_amount, valid_through=payload.valid_through, delivery_date=payload.delivery_date,
            event_date=payload.event_date, notes=payload.notes, pricing_approval_reason=payload.pricing_approval_reason,
            created_by_id=actor.id, status="DRAFT",
            is_demo=actor.is_demo or get_settings().active_env == "demo",
        )
        for line, price, result in zip(items, prices, totals.lines):
            product = line.product
            order.items.append(OrderItem(
                product_id=product.id, quantity=line.quantity, unit_price=price.value,
                product_snapshot={
                    "name": product.name, "sku": product.sku, "barcode": product.barcode,
                    "category": product.category.name if product.category else "", "hsn": product.hsn_code,
                },
                amounts_snapshot=_json_snapshot(asdict(result)),
            ))
        tx.add(order)
        tx.flush()
        _append_event(tx, order_id, actor, "QUOTATION_CREATED")
        return order_id

    result = journal_service.run_financial_write(db, "QUOTE_CREATE", key, payload, create, claims=claims)
    return to_order_read(db, get_order(db, result))


def transition_order(db: Session, order_id: UUID, target: str, key: str, *, claims: TokenClaims) -> OrderRead:
    from app.services.sale_service import load_priced_lines

    def change(tx: Session, actor: User, _settings: FinancialSettings) -> UUID:
        order = get_order(tx, order_id, lock=True)
        if target == "CONFIRMED" and order.status == "DRAFT":
            if order.valid_through < business_date():
                raise ApiError(409, "This quotation has expired.", "QUOTATION_EXPIRED")
            items = load_priced_lines(tx, conversion_payload(order, OrderCompletion()), lock=True)
            ensure_available_stock(tx, items)
            order.order_reference = counter_service.next_dated_document_ref(
                tx, prefix="ORD", model_cls=RetailOrder, column_attr=RetailOrder.order_reference,
                now=utc_now().astimezone(BUSINESS_ZONE),
            )
        elif target != "READY" or order.status != "CONFIRMED":
            raise ApiError(409, "The order cannot change to that status.", "ORDER_STATE")
        order.status = target
        _append_event(tx, order.id, actor, target)
        return order.id

    result = journal_service.run_financial_write(
        db, "ORDER_" + target, key, OrderAction(order_id=order_id), change, claims=claims, require_admin=True,
    )
    return to_order_read(db, get_order(db, result))


def record_advance(db: Session, order_id: UUID, payload: OrderAdvanceInput, key: str, *, claims: TokenClaims) -> OrderRead:
    def record(tx: Session, actor: User, _settings: FinancialSettings) -> UUID:
        order = get_order(tx, order_id, lock=True)
        if order.status not in RESERVED_STATUSES:
            raise ApiError(409, "Confirm the order before recording an advance.", "ORDER_STATE")
        outstanding = order.total_amount - _net_tenders(_payments(tx, order.id))
        if payload.tender.amount > outstanding:
            raise ApiError(409, "Advance exceeds the value remaining on the order.", "OVERPAYMENT")
        payment = journal_service.record_payment(
            tx, actor=actor, tender=payload.tender, direction="IN", purpose="ORDER_ADVANCE",
            contra_account="ADVANCES", customer_id=order.customer_id, note=payload.note, is_demo=order.is_demo,
        )
        tx.add(OrderTender(order_id=order.id, payment_id=payment.id))
        _append_event(tx, order.id, actor, "ADVANCE_RECORDED", payment.reference)
        return order.id

    result = journal_service.run_financial_write(
        db, "ORDER_ADVANCE", key, payload.model_copy(update={"order_id": order_id}), record, claims=claims, require_admin=True,
    )
    return to_order_read(db, get_order(db, result))


def cancel_order(db: Session, order_id: UUID, payload: OrderCancel, key: str, *, claims: TokenClaims) -> OrderRead:
    def cancel(tx: Session, actor: User, _settings: FinancialSettings) -> UUID:
        order = get_order(tx, order_id, lock=True)
        if order.status not in ("DRAFT", *RESERVED_STATUSES):
            raise ApiError(409, "This order can no longer be cancelled.", "ORDER_STATE")
        outstanding = _net_tenders(_payments(tx, order.id))
        if outstanding > ZERO:
            if payload.refund_method is None:
                raise ApiError(422, "Select the recorded payment method for the advance refund.", "REFUND_TENDER_REQUIRED")
            payment = journal_service.record_payment(
                tx, actor=actor, tender=TenderInput(method=payload.refund_method, amount=outstanding),
                direction="OUT", purpose="ADVANCE_REFUND", contra_account="ADVANCES",
                customer_id=order.customer_id, note=payload.reason, is_demo=order.is_demo,
            )
            tx.add(OrderTender(order_id=order.id, payment_id=payment.id))
            _append_event(tx, order.id, actor, "ADVANCE_REFUNDED", payment.reference)
        order.status = "CANCELLED"
        _append_event(tx, order.id, actor, "CANCELLED", payload.reason)
        return order.id

    result = journal_service.run_financial_write(
        db, "ORDER_CANCEL", key, payload.model_copy(update={"order_id": order_id}), cancel, claims=claims, require_admin=True,
    )
    return to_order_read(db, get_order(db, result))


def conversion_payload(order: RetailOrder, payload: OrderCompletion) -> SaleCreateRequest:
    return SaleCreateRequest(
        customer_id=order.customer_id, items=[
            SaleItemInput(product_id=row.product_id, quantity=row.quantity) for row in order.items
        ],
        payments=payload.payments, payment_due_date=payload.payment_due_date,
        credit_override_reason=payload.credit_override_reason,
        pricing_approval_reason=payload.pricing_approval_reason or order.pricing_approval_reason,
        **{key: order.tax_snapshot[key] for key in ("tax_supply_type", "discount_mode")},
        extra_discount_amount=Decimal(order.tax_snapshot["extra_discount_input"]),
    )


def conversion_terms(
    db: Session, order: RetailOrder, store: StoreSetting, items: list[pricing_service.PriceLine],
) -> tuple[ComputedSaleTotals, list[pricing_service.SelectedPrice], Decimal]:
    if any(order.tax_snapshot[key] != value for key, value in _tax_identity(store).items()):
        raise ApiError(409, "The store GST registration changed. Create an updated quotation before invoicing.", "ORDER_TAX_CHANGED")
    by_product = {row.product_id: row for row in order.items}
    lines, prices = [], []
    for line in items:
        row = by_product[line.product.id]
        amounts = {
            key: value if key == "effective_tax_mode" else Decimal(value)
            for key, value in row.amounts_snapshot.items()
        }
        cost = q2((line.product.purchase_price_exact or line.product.purchase_price) * line.quantity)
        lines.append(replace(ComputedTaxLine(**amounts), total_cost=cost))
        prices.append(pricing_service.SelectedPrice(row.unit_price, "AGREED"))
    snapshot = {key: value if key == "bill_type" else Decimal(value) for key, value in order.totals_snapshot.items()}
    snapshot["gross_profit"] = snapshot["taxable_amount"] - sum((line.total_cost for line in lines), ZERO)
    return ComputedSaleTotals(lines=lines, **snapshot), prices, _net_tenders(_payments(db, order.id))


def complete_conversion(db: Session, order: RetailOrder, sale: Sale, actor: User, advance: Decimal) -> None:
    if advance > ZERO:
        journal_service.post_journal(
            db, source_type="ORDER", source_id=order.id, event_type="ORDER_ADVANCE_APPLIED", actor=actor,
            customer_id=order.customer_id, is_demo=order.is_demo,
            postings=[journal_service.Posting("ADVANCES", "RECEIVABLE", advance)],
        )
    order.completed_sale_id = sale.id
    order.status = "COMPLETED"
    _append_event(db, order.id, actor, "COMPLETED", sale.invoice_number)

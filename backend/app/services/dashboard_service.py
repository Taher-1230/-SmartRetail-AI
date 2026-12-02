from collections import defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.product import Product
from app.models.sale import Sale, SaleItem
from app.models.sales_return import ReturnItem, SalesReturn
from app.schemas.dashboard import (
    CategorySalesPointRead,
    DashboardSummaryRead,
    RevenueTrendPointRead,
    TopProductPointRead,
)


def _cutoff_for_range(
    range_key: str,
    start_date: str | None = None,
    end_date: str | None = None,
) -> tuple[datetime | None, datetime | None]:
    if start_date or end_date:
        start_dt = (
            datetime.fromisoformat(start_date).replace(tzinfo=timezone.utc)
            if start_date
            else None
        )
        end_dt = (
            datetime.fromisoformat(end_date).replace(hour=23, minute=59, second=59, tzinfo=timezone.utc)
            if end_date
            else None
        )
        return start_dt, end_dt

    if range_key == "all":
        return None, None
    days_map = {"7d": 7, "30d": 30, "90d": 90}
    days = days_map.get(range_key, 30)
    now = datetime.now(timezone.utc)
    cutoff = (now - timedelta(days=days - 1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return cutoff, None


def _net_sale_expr():
    return func.coalesce(Sale.taxable_amount, Sale.total_amount - Sale.tax_amount)


def _net_sale_item_expr():
    return func.coalesce(SaleItem.taxable_value, SaleItem.line_total - SaleItem.tax_amount)


def get_dashboard_summary(
    db: Session,
    *,
    range_key: str = "30d",
    start_date: str | None = None,
    end_date: str | None = None,
    exclude_demo: bool = False,
    include_profit: bool = True,
) -> DashboardSummaryRead:
    start_dt, end_dt = _cutoff_for_range(range_key, start_date, end_date)
    stmt = select(
        func.coalesce(func.sum(_net_sale_expr()), 0),
        func.coalesce(func.sum(Sale.tax_amount), 0),
        func.coalesce(func.sum(Sale.gross_profit), 0),
        func.count(Sale.id),
    )
    if exclude_demo:
        stmt = stmt.where(Sale.is_demo.is_(False), Sale.bill_type != "LEGACY_DEMO")
    if start_dt is not None:
        stmt = stmt.where(Sale.created_at >= start_dt)
    if end_dt is not None:
        stmt = stmt.where(Sale.created_at <= end_dt)

    net_rev_raw, tax_raw, gross_profit_raw, txn_count = db.execute(stmt).one()

    ret_stmt = select(
        func.coalesce(func.sum(SalesReturn.subtotal_refund), 0),
        func.coalesce(func.sum(SalesReturn.tax_refund), 0),
        func.coalesce(func.sum(SalesReturn.profit_reversal), 0),
    )
    if exclude_demo:
        ret_stmt = ret_stmt.join(Sale, SalesReturn.sale_id == Sale.id).where(
            Sale.is_demo.is_(False), Sale.bill_type != "LEGACY_DEMO"
        )
    if start_dt is not None:
        ret_stmt = ret_stmt.where(SalesReturn.created_at >= start_dt)
    if end_dt is not None:
        ret_stmt = ret_stmt.where(SalesReturn.created_at <= end_dt)
    ret_rev_raw, ret_tax_raw, ret_profit_raw = db.execute(ret_stmt).one()

    total_revenue = Decimal(str(net_rev_raw)) - Decimal(str(ret_rev_raw))
    tax_collected = Decimal(str(tax_raw)) - Decimal(str(ret_tax_raw))
    gross_profit = Decimal(str(gross_profit_raw)) - Decimal(str(ret_profit_raw))
    total_transactions = int(txn_count or 0)

    avg_order = (
        (Decimal(str(net_rev_raw)) / total_transactions).quantize(Decimal("0.01"))
        if total_transactions > 0
        else Decimal("0.00")
    )
    margin_pct = (
        round(float((gross_profit / total_revenue) * Decimal("100")), 1)
        if total_revenue > 0
        else 0.0
    )

    low_stock_count = int(
        db.scalar(
            select(func.count(Product.id)).where(
                Product.is_active.is_(True),
                Product.stock_quantity > 0,
                Product.stock_quantity <= Product.reorder_threshold,
            )
        )
        or 0
    )
    out_of_stock_count = int(
        db.scalar(
            select(func.count(Product.id)).where(
                Product.is_active.is_(True),
                Product.stock_quantity == 0,
            )
        )
        or 0
    )

    return DashboardSummaryRead(
        total_revenue=total_revenue,
        tax_collected=tax_collected,
        gross_profit=gross_profit if include_profit else None,
        profit_margin_percent=margin_pct if include_profit else None,
        total_transactions=total_transactions,
        average_order_value=avg_order,
        low_stock_count=low_stock_count,
        out_of_stock_count=out_of_stock_count,
    )


def get_revenue_trend(
    db: Session,
    *,
    range_key: str = "30d",
    start_date: str | None = None,
    end_date: str | None = None,
    exclude_demo: bool = False,
    include_profit: bool = True,
) -> list[RevenueTrendPointRead]:
    start_dt, end_dt = _cutoff_for_range(range_key, start_date, end_date)
    stmt = select(Sale.created_at, _net_sale_expr(), Sale.gross_profit)
    if exclude_demo:
        stmt = stmt.where(Sale.is_demo.is_(False), Sale.bill_type != "LEGACY_DEMO")
    if start_dt is not None:
        stmt = stmt.where(Sale.created_at >= start_dt)
    if end_dt is not None:
        stmt = stmt.where(Sale.created_at <= end_dt)

    rows = db.execute(stmt).all()
    buckets: dict[str, dict[str, object]] = {}

    if range_key in {"7d", "30d", "90d"} and not start_date and not end_date:
        days = {"7d": 7, "30d": 30, "90d": 90}[range_key]
        now = datetime.now(timezone.utc)
        for offset in range(days - 1, -1, -1):
            d = now - timedelta(days=offset)
            key = d.strftime("%Y-%m-%d")
            buckets[key] = {
                "label": d.strftime("%d %b"),
                "revenue": Decimal("0.00"),
                "profit": Decimal("0.00"),
                "transactions": 0,
            }

    for created_at, net_rev, gross_profit in rows:
        key = created_at.strftime("%Y-%m-%d")
        if key not in buckets:
            buckets[key] = {
                "label": created_at.strftime("%d %b"),
                "revenue": Decimal("0.00"),
                "profit": Decimal("0.00"),
                "transactions": 0,
            }
        buckets[key]["revenue"] = Decimal(str(buckets[key]["revenue"])) + Decimal(str(net_rev))
        buckets[key]["profit"] = Decimal(str(buckets[key]["profit"])) + Decimal(str(gross_profit))
        buckets[key]["transactions"] = int(buckets[key]["transactions"]) + 1

    ret_stmt = select(SalesReturn.created_at, SalesReturn.subtotal_refund, SalesReturn.profit_reversal)
    if exclude_demo:
        ret_stmt = ret_stmt.join(Sale, SalesReturn.sale_id == Sale.id).where(
            Sale.is_demo.is_(False), Sale.bill_type != "LEGACY_DEMO"
        )
    if start_dt is not None:
        ret_stmt = ret_stmt.where(SalesReturn.created_at >= start_dt)
    if end_dt is not None:
        ret_stmt = ret_stmt.where(SalesReturn.created_at <= end_dt)
    for ret_at, sub_ref, prof_rev in db.execute(ret_stmt).all():
        key = ret_at.strftime("%Y-%m-%d")
        if key not in buckets:
            buckets[key] = {
                "label": ret_at.strftime("%d %b"),
                "revenue": Decimal("0.00"),
                "profit": Decimal("0.00"),
                "transactions": 0,
            }
        buckets[key]["revenue"] = Decimal(str(buckets[key]["revenue"])) - Decimal(str(sub_ref))
        buckets[key]["profit"] = Decimal(str(buckets[key]["profit"])) - Decimal(str(prof_rev))

    return [
        RevenueTrendPointRead(
            date_key=date_key,
            label=str(val["label"]),
            revenue=Decimal(str(val["revenue"])),
            profit=Decimal(str(val["profit"])) if include_profit else None,
            transactions=int(val["transactions"]),
        )
        for date_key, val in sorted(buckets.items(), key=lambda pair: pair[0])
    ]


def get_category_sales(
    db: Session,
    *,
    range_key: str = "30d",
    start_date: str | None = None,
    end_date: str | None = None,
    exclude_demo: bool = False,
) -> list[CategorySalesPointRead]:
    start_dt, end_dt = _cutoff_for_range(range_key, start_date, end_date)
    stmt = select(
        SaleItem.category_name_snapshot,
        func.coalesce(func.sum(_net_sale_item_expr()), 0),
        func.coalesce(func.sum(SaleItem.quantity), 0),
    ).join(Sale, SaleItem.sale_id == Sale.id)

    if exclude_demo:
        stmt = stmt.where(Sale.is_demo.is_(False), Sale.bill_type != "LEGACY_DEMO")
    if start_dt is not None:
        stmt = stmt.where(Sale.created_at >= start_dt)
    if end_dt is not None:
        stmt = stmt.where(Sale.created_at <= end_dt)

    stmt = stmt.group_by(SaleItem.category_name_snapshot)
    rows = db.execute(stmt).all()

    by_cat: dict[str, list[Decimal | int]] = {
        cat: [Decimal(str(rev)), int(units)] for cat, rev, units in rows
    }

    ret_stmt = (
        select(
            SaleItem.category_name_snapshot,
            func.coalesce(func.sum(ReturnItem.net_refund_amount), 0),
            func.coalesce(func.sum(ReturnItem.quantity), 0),
        )
        .join(SaleItem, ReturnItem.sale_item_id == SaleItem.id)
        .join(SalesReturn, ReturnItem.return_id == SalesReturn.id)
    )
    if exclude_demo:
        ret_stmt = ret_stmt.join(Sale, SalesReturn.sale_id == Sale.id).where(
            Sale.is_demo.is_(False), Sale.bill_type != "LEGACY_DEMO"
        )
    if start_dt is not None:
        ret_stmt = ret_stmt.where(SalesReturn.created_at >= start_dt)
    if end_dt is not None:
        ret_stmt = ret_stmt.where(SalesReturn.created_at <= end_dt)
    ret_stmt = ret_stmt.group_by(SaleItem.category_name_snapshot)
    for cat, rev_ref, qty_ref in db.execute(ret_stmt).all():
        if cat in by_cat:
            by_cat[cat][0] = Decimal(str(by_cat[cat][0])) - Decimal(str(rev_ref))
            by_cat[cat][1] = max(0, int(by_cat[cat][1]) - int(qty_ref))

    results = [
        CategorySalesPointRead(
            category=cat,
            revenue=Decimal(str(vals[0])),
            units_sold=int(vals[1]),
        )
        for cat, vals in by_cat.items()
    ]
    return sorted(results, key=lambda r: r.revenue, reverse=True)


def get_top_products(
    db: Session,
    *,
    range_key: str = "30d",
    limit: int = 5,
    start_date: str | None = None,
    end_date: str | None = None,
    exclude_demo: bool = False,
) -> list[TopProductPointRead]:
    start_dt, end_dt = _cutoff_for_range(range_key, start_date, end_date)
    stmt = (
        select(
            SaleItem.product_id,
            SaleItem.product_name_snapshot,
            SaleItem.sku_snapshot,
            SaleItem.category_name_snapshot,
            SaleItem.quantity,
            _net_sale_item_expr(),
        )
        .join(Sale, SaleItem.sale_id == Sale.id)
    )
    if exclude_demo:
        stmt = stmt.where(Sale.is_demo.is_(False), Sale.bill_type != "LEGACY_DEMO")
    if start_dt is not None:
        stmt = stmt.where(Sale.created_at >= start_dt)
    if end_dt is not None:
        stmt = stmt.where(Sale.created_at <= end_dt)

    rows = db.execute(stmt).all()
    grouped: dict[str, dict[str, object]] = defaultdict(dict)
    for pid, name, sku, cat, qty, net_line in rows:
        key = str(pid)
        if key not in grouped:
            grouped[key] = {
                "product_id": pid,
                "product_name": name,
                "sku": sku,
                "category": cat,
                "units_sold": 0,
                "revenue": Decimal("0.00"),
            }
        grouped[key]["units_sold"] = int(grouped[key]["units_sold"]) + int(qty)
        grouped[key]["revenue"] = Decimal(str(grouped[key]["revenue"])) + Decimal(str(net_line))

    ret_stmt = (
        select(
            ReturnItem.product_id,
            ReturnItem.quantity,
            ReturnItem.net_refund_amount,
        )
        .join(SalesReturn, ReturnItem.return_id == SalesReturn.id)
    )
    if exclude_demo:
        ret_stmt = ret_stmt.join(Sale, SalesReturn.sale_id == Sale.id).where(
            Sale.is_demo.is_(False), Sale.bill_type != "LEGACY_DEMO"
        )
    if start_dt is not None:
        ret_stmt = ret_stmt.where(SalesReturn.created_at >= start_dt)
    if end_dt is not None:
        ret_stmt = ret_stmt.where(SalesReturn.created_at <= end_dt)
    for pid, qty_ref, net_ref in db.execute(ret_stmt).all():
        key = str(pid)
        if key in grouped:
            grouped[key]["units_sold"] = max(0, int(grouped[key]["units_sold"]) - int(qty_ref))
            grouped[key]["revenue"] = Decimal(str(grouped[key]["revenue"])) - Decimal(str(net_ref))

    sorted_items = sorted(grouped.values(), key=lambda x: Decimal(str(x["revenue"])), reverse=True)[:limit]
    return [
        TopProductPointRead(
            product_id=item["product_id"],  # type: ignore[arg-type]
            product_name=str(item["product_name"]),
            sku=str(item["sku"]),
            category=str(item["category"]),
            units_sold=int(item["units_sold"]),
            revenue=Decimal(str(item["revenue"])),
        )
        for item in sorted_items
    ]

from collections import defaultdict
from datetime import date, datetime, timedelta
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
from app.utils.business_time import business_date, business_range
from app.utils.errors import ApiError
from app.utils.money import q2, raw_money_expr, raw_sum_money, sum_money_to_decimal


def _cutoff_for_range(
    range_key: str,
    start_date: str | None = None,
    end_date: str | None = None,
) -> tuple[datetime | None, datetime | None]:
    if start_date or end_date:
        try:
            start = date.fromisoformat(start_date) if start_date else None
            end = date.fromisoformat(end_date) if end_date else None
            first, after = business_range(start or end, end or start)
        except (ValueError, OverflowError) as exc:
            raise ApiError(422, "Choose valid dates in chronological order.", "INVALID_DATE_RANGE") from exc
        return first if start else None, after if end else None

    if range_key == "all":
        return None, None
    days_map = {"7d": 7, "30d": 30, "90d": 90}
    days = days_map.get(range_key, 30)
    today = business_date()
    return business_range(today - timedelta(days=days - 1), today)


def _net_sale_expr(dialect_name: str):
    taxable = raw_money_expr(Sale.taxable_amount, dialect_name)
    total = raw_money_expr(Sale.total_amount, dialect_name)
    tax = raw_money_expr(Sale.tax_amount, dialect_name)
    return func.coalesce(taxable, total - tax)


def _net_sale_item_expr(dialect_name: str):
    taxable = raw_money_expr(SaleItem.taxable_value, dialect_name)
    line_total = raw_money_expr(SaleItem.line_total, dialect_name)
    tax = raw_money_expr(SaleItem.tax_amount, dialect_name)
    return func.coalesce(taxable, line_total - tax)


def get_dashboard_summary(
    db: Session,
    *,
    range_key: str = "30d",
    start_date: str | None = None,
    end_date: str | None = None,
    exclude_demo: bool = False,
    include_profit: bool = True,
) -> DashboardSummaryRead:
    dialect = db.get_bind().dialect.name
    start_dt, end_dt = _cutoff_for_range(range_key, start_date, end_date)
    stmt = select(
        raw_sum_money(_net_sale_expr(dialect), dialect),
        raw_sum_money(Sale.tax_amount, dialect),
        raw_sum_money(Sale.gross_profit, dialect),
        func.count(Sale.id),
    )
    if exclude_demo:
        stmt = stmt.where(Sale.is_demo.is_(False), Sale.bill_type != "LEGACY_DEMO")
    if start_dt is not None:
        stmt = stmt.where(Sale.created_at >= start_dt)
    if end_dt is not None:
        stmt = stmt.where(Sale.created_at < end_dt)

    net_rev_raw, tax_raw, gross_profit_raw, txn_count = db.execute(stmt).one()

    ret_stmt = select(
        raw_sum_money(SalesReturn.subtotal_refund, dialect),
        raw_sum_money(SalesReturn.tax_refund, dialect),
        raw_sum_money(SalesReturn.profit_reversal, dialect),
    )
    if exclude_demo:
        ret_stmt = ret_stmt.join(Sale, SalesReturn.sale_id == Sale.id).where(
            Sale.is_demo.is_(False), Sale.bill_type != "LEGACY_DEMO"
        )
    if start_dt is not None:
        ret_stmt = ret_stmt.where(SalesReturn.created_at >= start_dt)
    if end_dt is not None:
        ret_stmt = ret_stmt.where(SalesReturn.created_at < end_dt)
    ret_rev_raw, ret_tax_raw, ret_profit_raw = db.execute(ret_stmt).one()

    gross_net_rev = sum_money_to_decimal(dialect, net_rev_raw)
    total_revenue = gross_net_rev - sum_money_to_decimal(dialect, ret_rev_raw)
    tax_collected = sum_money_to_decimal(dialect, tax_raw) - sum_money_to_decimal(dialect, ret_tax_raw)
    gross_profit = sum_money_to_decimal(dialect, gross_profit_raw) - sum_money_to_decimal(
        dialect, ret_profit_raw
    )
    total_transactions = int(txn_count or 0)

    avg_order = (
        q2(gross_net_rev / Decimal(total_transactions))
        if total_transactions > 0
        else Decimal("0.00")
    )
    margin_dec = (
        ((gross_profit / total_revenue) * Decimal("100")).quantize(Decimal("0.1"))
        if total_revenue > Decimal("0.00")
        else Decimal("0.0")
    )
    margin_pct = float(margin_dec)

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
    dialect = db.get_bind().dialect.name
    start_dt, end_dt = _cutoff_for_range(range_key, start_date, end_date)
    stmt = select(
        Sale.created_at,
        raw_money_expr(_net_sale_expr(dialect), dialect),
        Sale.gross_profit,
    )
    if exclude_demo:
        stmt = stmt.where(Sale.is_demo.is_(False), Sale.bill_type != "LEGACY_DEMO")
    if start_dt is not None:
        stmt = stmt.where(Sale.created_at >= start_dt)
    if end_dt is not None:
        stmt = stmt.where(Sale.created_at < end_dt)

    rows = db.execute(stmt).all()
    buckets: dict[str, dict[str, object]] = {}

    if range_key in {"7d", "30d", "90d"} and not start_date and not end_date:
        days = {"7d": 7, "30d": 30, "90d": 90}[range_key]
        today = business_date()
        for offset in range(days - 1, -1, -1):
            d = today - timedelta(days=offset)
            key = d.strftime("%Y-%m-%d")
            buckets[key] = {
                "label": d.strftime("%d %b"),
                "revenue": Decimal("0.00"),
                "profit": Decimal("0.00"),
                "transactions": 0,
            }

    for created_at, net_rev_raw, gross_profit in rows:
        local_day = business_date(created_at)
        key = local_day.isoformat()
        if key not in buckets:
            buckets[key] = {
                "label": local_day.strftime("%d %b"),
                "revenue": Decimal("0.00"),
                "profit": Decimal("0.00"),
                "transactions": 0,
            }
        net_rev = sum_money_to_decimal(dialect, net_rev_raw)
        buckets[key]["revenue"] = buckets[key]["revenue"] + net_rev  # type: ignore[operator]
        buckets[key]["profit"] = buckets[key]["profit"] + gross_profit  # type: ignore[operator]
        buckets[key]["transactions"] = int(buckets[key]["transactions"]) + 1  # type: ignore[arg-type]

    ret_stmt = select(SalesReturn.created_at, SalesReturn.subtotal_refund, SalesReturn.profit_reversal)
    if exclude_demo:
        ret_stmt = ret_stmt.join(Sale, SalesReturn.sale_id == Sale.id).where(
            Sale.is_demo.is_(False), Sale.bill_type != "LEGACY_DEMO"
        )
    if start_dt is not None:
        ret_stmt = ret_stmt.where(SalesReturn.created_at >= start_dt)
    if end_dt is not None:
        ret_stmt = ret_stmt.where(SalesReturn.created_at < end_dt)
    for ret_at, sub_ref, prof_rev in db.execute(ret_stmt).all():
        local_day = business_date(ret_at)
        key = local_day.isoformat()
        if key not in buckets:
            buckets[key] = {
                "label": local_day.strftime("%d %b"),
                "revenue": Decimal("0.00"),
                "profit": Decimal("0.00"),
                "transactions": 0,
            }
        buckets[key]["revenue"] = buckets[key]["revenue"] - sub_ref  # type: ignore[operator]
        buckets[key]["profit"] = buckets[key]["profit"] - prof_rev  # type: ignore[operator]

    return [
        RevenueTrendPointRead(
            date_key=date_key,
            label=str(val["label"]),
            revenue=val["revenue"],  # type: ignore[arg-type]
            profit=val["profit"] if include_profit else None,  # type: ignore[arg-type]
            transactions=int(val["transactions"]),  # type: ignore[arg-type]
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
    dialect = db.get_bind().dialect.name
    start_dt, end_dt = _cutoff_for_range(range_key, start_date, end_date)
    stmt = select(
        SaleItem.category_name_snapshot,
        raw_sum_money(_net_sale_item_expr(dialect), dialect),
        func.coalesce(func.sum(SaleItem.quantity), 0),
    ).join(Sale, SaleItem.sale_id == Sale.id)

    if exclude_demo:
        stmt = stmt.where(Sale.is_demo.is_(False), Sale.bill_type != "LEGACY_DEMO")
    if start_dt is not None:
        stmt = stmt.where(Sale.created_at >= start_dt)
    if end_dt is not None:
        stmt = stmt.where(Sale.created_at < end_dt)

    stmt = stmt.group_by(SaleItem.category_name_snapshot)
    rows = db.execute(stmt).all()

    by_cat: dict[str, list[Decimal | int]] = {
        cat: [sum_money_to_decimal(dialect, rev_raw), int(units)] for cat, rev_raw, units in rows
    }

    ret_stmt = (
        select(
            SaleItem.category_name_snapshot,
            raw_sum_money(ReturnItem.net_refund_amount, dialect),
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
        ret_stmt = ret_stmt.where(SalesReturn.created_at < end_dt)
    ret_stmt = ret_stmt.group_by(SaleItem.category_name_snapshot)
    for cat, rev_ref_raw, qty_ref in db.execute(ret_stmt).all():
        if cat in by_cat:
            by_cat[cat][0] = by_cat[cat][0] - sum_money_to_decimal(dialect, rev_ref_raw)  # type: ignore[operator]
            by_cat[cat][1] = max(0, int(by_cat[cat][1]) - int(qty_ref))

    results = [
        CategorySalesPointRead(
            category=cat,
            revenue=vals[0],  # type: ignore[arg-type]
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
    dialect = db.get_bind().dialect.name
    start_dt, end_dt = _cutoff_for_range(range_key, start_date, end_date)
    stmt = (
        select(
            SaleItem.product_id,
            SaleItem.product_name_snapshot,
            SaleItem.sku_snapshot,
            SaleItem.category_name_snapshot,
            SaleItem.quantity,
            raw_money_expr(_net_sale_item_expr(dialect), dialect),
        )
        .join(Sale, SaleItem.sale_id == Sale.id)
    )
    if exclude_demo:
        stmt = stmt.where(Sale.is_demo.is_(False), Sale.bill_type != "LEGACY_DEMO")
    if start_dt is not None:
        stmt = stmt.where(Sale.created_at >= start_dt)
    if end_dt is not None:
        stmt = stmt.where(Sale.created_at < end_dt)

    rows = db.execute(stmt).all()
    grouped: dict[str, dict[str, object]] = defaultdict(dict)
    for pid, name, sku, cat, qty, net_line_raw in rows:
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
        grouped[key]["revenue"] = grouped[key]["revenue"] + sum_money_to_decimal(  # type: ignore[operator]
            dialect, net_line_raw
        )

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
        ret_stmt = ret_stmt.where(SalesReturn.created_at < end_dt)
    for pid, qty_ref, net_ref in db.execute(ret_stmt).all():
        key = str(pid)
        if key in grouped:
            grouped[key]["units_sold"] = max(0, int(grouped[key]["units_sold"]) - int(qty_ref))
            grouped[key]["revenue"] = grouped[key]["revenue"] - net_ref  # type: ignore[operator]

    sorted_items = sorted(grouped.values(), key=lambda x: x["revenue"], reverse=True)[:limit]  # type: ignore[arg-type, return-value]
    return [
        TopProductPointRead(
            product_id=item["product_id"],  # type: ignore[arg-type]
            product_name=str(item["product_name"]),
            sku=str(item["sku"]),
            category=str(item["category"]),
            units_sold=int(item["units_sold"]),
            revenue=item["revenue"],  # type: ignore[arg-type]
        )
        for item in sorted_items
    ]

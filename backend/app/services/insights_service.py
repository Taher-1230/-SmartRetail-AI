"""Genuine database-backed descriptive Business Insights (zero ML or simulated predictions)."""

from collections import defaultdict
from decimal import Decimal
import math

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.models.product import Product
from app.models.sale import Sale, SaleItem
from app.models.sales_return import ReturnItem, SalesReturn
from app.schemas.insights import (
    BusinessInsightsRead,
    RestockRuleRecommendationRead,
    SlowMovingProductRead,
    StockAlertItemRead,
)
from app.services import dashboard_service
from app.utils.money import raw_money_expr, raw_sum_money, sum_money_to_decimal


def _window_days(range_key: str) -> int:
    return {"7d": 7, "30d": 30, "90d": 90, "all": 90}.get(range_key, 30)


def get_business_insights(
    db: Session,
    *,
    range_key: str = "30d",
    exclude_demo: bool = True,
    include_profit: bool = True,
) -> BusinessInsightsRead:
    dialect = db.get_bind().dialect.name
    start_dt, _ = dashboard_service._cutoff_for_range(range_key)  # noqa: SLF001
    window_days = _window_days(range_key)

    actual_count_stmt = select(func.count(Sale.id)).where(
        Sale.is_demo.is_(False),
        Sale.bill_type != "LEGACY_DEMO",
    )
    demo_count_stmt = select(func.count(Sale.id)).where(
        (Sale.is_demo.is_(True)) | (Sale.bill_type == "LEGACY_DEMO")
    )
    if start_dt is not None:
        actual_count_stmt = actual_count_stmt.where(Sale.created_at >= start_dt)
        demo_count_stmt = demo_count_stmt.where(Sale.created_at >= start_dt)

    actual_txns = int(db.scalar(actual_count_stmt) or 0)
    demo_txns = int(db.scalar(demo_count_stmt) or 0)
    has_sufficient_history = actual_txns >= 5 if exclude_demo else (actual_txns + demo_txns) >= 5

    history_note = (
        f"Computed strictly from {actual_txns} actual transaction(s); {demo_txns} demo/test record(s) excluded."
        if exclude_demo
        else f"Computed across {actual_txns + demo_txns} transaction(s) (includes {demo_txns} demo/test record(s))."
    )

    summary = dashboard_service.get_dashboard_summary(
        db,
        range_key=range_key,
        exclude_demo=exclude_demo,
        include_profit=include_profit,
    )
    sales_trend = dashboard_service.get_revenue_trend(
        db,
        range_key=range_key,
        exclude_demo=exclude_demo,
        include_profit=include_profit,
    )
    category_performance = dashboard_service.get_category_sales(
        db,
        range_key=range_key,
        exclude_demo=exclude_demo,
    )
    bestselling_products = dashboard_service.get_top_products(
        db,
        range_key=range_key,
        limit=8,
        exclude_demo=exclude_demo,
    )

    active_products = (
        db.scalars(
            select(Product)
            .options(joinedload(Product.category))
            .where(Product.is_active.is_(True))
            .order_by(Product.stock_quantity.asc(), Product.name.asc())
        )
        .unique()
        .all()
    )

    low_stock_products: list[StockAlertItemRead] = []
    out_of_stock_products: list[StockAlertItemRead] = []
    for prod in active_products:
        cat_name = prod.category.name if prod.category else ""
        item = StockAlertItemRead(
            product_id=prod.id,
            product_name=prod.name,
            sku=prod.sku,
            category=cat_name,
            stock_quantity=prod.stock_quantity,
            reorder_threshold=prod.reorder_threshold,
            selling_price=prod.selling_price,
        )
        if prod.stock_quantity == 0:
            out_of_stock_products.append(item)
        elif prod.stock_quantity <= prod.reorder_threshold:
            low_stock_products.append(item)

    # Aggregate net units sold and revenue per product within selected window
    item_net_expr = func.coalesce(
        raw_money_expr(SaleItem.taxable_value, dialect),
        raw_money_expr(SaleItem.line_total, dialect) - raw_money_expr(SaleItem.tax_amount, dialect),
    )
    sold_stmt = select(
        SaleItem.product_id,
        func.coalesce(func.sum(SaleItem.quantity), 0),
        raw_sum_money(item_net_expr, dialect),
    ).join(Sale, SaleItem.sale_id == Sale.id)
    if exclude_demo:
        sold_stmt = sold_stmt.where(Sale.is_demo.is_(False), Sale.bill_type != "LEGACY_DEMO")
    if start_dt is not None:
        sold_stmt = sold_stmt.where(Sale.created_at >= start_dt)
    sold_stmt = sold_stmt.group_by(SaleItem.product_id)

    units_map: dict[str, int] = defaultdict(int)
    rev_map: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    for pid, qty, rev_raw in db.execute(sold_stmt).all():
        key = str(pid)
        units_map[key] += int(qty or 0)
        rev_map[key] += sum_money_to_decimal(dialect, rev_raw)

    ret_stmt = (
        select(
            ReturnItem.product_id,
            func.coalesce(func.sum(ReturnItem.quantity), 0),
            raw_sum_money(ReturnItem.net_refund_amount, dialect),
        )
        .join(SalesReturn, ReturnItem.return_id == SalesReturn.id)
        .join(Sale, SalesReturn.sale_id == Sale.id)
    )
    if exclude_demo:
        ret_stmt = ret_stmt.where(Sale.is_demo.is_(False), Sale.bill_type != "LEGACY_DEMO")
    if start_dt is not None:
        ret_stmt = ret_stmt.where(SalesReturn.created_at >= start_dt)
    ret_stmt = ret_stmt.group_by(ReturnItem.product_id)

    for pid, qty_ret, rev_ret_raw in db.execute(ret_stmt).all():
        key = str(pid)
        units_map[key] = max(0, units_map[key] - int(qty_ret or 0))
        rev_map[key] = max(Decimal("0.00"), rev_map[key] - sum_money_to_decimal(dialect, rev_ret_raw))

    # Slow-moving products: surfaced ONLY when sufficient sales history exists
    slow_moving: list[SlowMovingProductRead] = []
    if has_sufficient_history:
        candidates = [
            prod
            for prod in active_products
            if prod.stock_quantity > 0 and units_map[str(prod.id)] <= 1
        ]
        candidates.sort(key=lambda p: (units_map[str(p.id)], -p.stock_quantity, p.name))
        for prod in candidates[:8]:
            key = str(prod.id)
            slow_moving.append(
                SlowMovingProductRead(
                    product_id=prod.id,
                    product_name=prod.name,
                    sku=prod.sku,
                    category=prod.category.name if prod.category else "",
                    stock_quantity=prod.stock_quantity,
                    units_sold_in_window=units_map[key],
                    revenue_in_window=rev_map[key],
                )
            )

    # Transparent deterministic rule-based restock recommendations
    restock_recs: list[RestockRuleRecommendationRead] = []
    for prod in active_products:
        key = str(prod.id)
        sold = units_map[key]
        avg_daily = round(sold / max(1, window_days), 2)
        days_cover = round(prod.stock_quantity / avg_daily, 1) if avg_daily > 0 else None
        target_buffer = max(prod.reorder_threshold * 2, math.ceil(avg_daily * 14), 5)

        rule_triggered: str | None = None
        rationale = ""
        suggested = 0

        if prod.stock_quantity == 0:
            rule_triggered = "OUT_OF_STOCK"
            suggested = target_buffer
            rationale = (
                f"Stock is 0 (threshold {prod.reorder_threshold}); target max(2x threshold, 14-day sales cover, 5)."
            )
        elif prod.stock_quantity <= prod.reorder_threshold:
            rule_triggered = "BELOW_REORDER_THRESHOLD"
            suggested = max(1, target_buffer - prod.stock_quantity)
            rationale = (
                f"Stock {prod.stock_quantity} <= threshold {prod.reorder_threshold}; top up to target {target_buffer} units."
            )
        elif avg_daily > 0 and days_cover is not None and days_cover < 10.0:
            rule_triggered = "LOW_DAYS_OF_COVER"
            suggested = max(1, math.ceil(avg_daily * 14) - prod.stock_quantity)
            rationale = (
                f"Recent velocity {avg_daily}/day leaves {days_cover} days of cover (<10d rule); top up to 14-day cover."
            )

        if rule_triggered is not None:
            restock_recs.append(
                RestockRuleRecommendationRead(
                    product_id=prod.id,
                    product_name=prod.name,
                    sku=prod.sku,
                    category=prod.category.name if prod.category else "",
                    current_stock=prod.stock_quantity,
                    reorder_threshold=prod.reorder_threshold,
                    units_sold_in_window=sold,
                    avg_daily_units=avg_daily,
                    estimated_days_of_cover=days_cover,
                    suggested_order_qty=suggested,
                    rule_triggered=rule_triggered,
                    rationale=rationale,
                )
            )

    restock_recs.sort(key=lambda r: (r.current_stock > 0, r.current_stock - r.reorder_threshold, -r.suggested_order_qty))

    return BusinessInsightsRead(
        range_key=range_key,
        exclude_demo=exclude_demo,
        actual_transactions_count=actual_txns,
        demo_transactions_excluded_count=demo_txns if exclude_demo else 0,
        has_sufficient_history=has_sufficient_history,
        history_note=history_note,
        summary=summary,
        sales_trend=sales_trend,
        category_performance=category_performance,
        bestselling_products=bestselling_products,
        low_stock_products=low_stock_products,
        out_of_stock_products=out_of_stock_products,
        slow_moving_products=slow_moving,
        restock_recommendations=restock_recs[:15],
    )

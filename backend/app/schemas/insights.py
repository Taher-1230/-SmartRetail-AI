import uuid
from decimal import Decimal

from app.schemas.common import CamelModel, Money
from app.schemas.dashboard import (
    CategorySalesPointRead,
    DashboardSummaryRead,
    RevenueTrendPointRead,
    TopProductPointRead,
)


class StockAlertItemRead(CamelModel):
    product_id: uuid.UUID
    product_name: str
    sku: str
    category: str
    stock_quantity: int
    reorder_threshold: int
    selling_price: Money


class SlowMovingProductRead(CamelModel):
    product_id: uuid.UUID
    product_name: str
    sku: str
    category: str
    stock_quantity: int
    units_sold_in_window: int
    revenue_in_window: Money


class RestockRuleRecommendationRead(CamelModel):
    product_id: uuid.UUID
    product_name: str
    sku: str
    category: str
    current_stock: int
    reorder_threshold: int
    units_sold_in_window: int
    avg_daily_units: float
    estimated_days_of_cover: float | None
    suggested_order_qty: int
    rule_triggered: str
    rationale: str


class BusinessInsightsRead(CamelModel):
    range_key: str
    exclude_demo: bool
    actual_transactions_count: int
    demo_transactions_excluded_count: int
    has_sufficient_history: bool
    history_note: str
    summary: DashboardSummaryRead
    sales_trend: list[RevenueTrendPointRead]
    category_performance: list[CategorySalesPointRead]
    bestselling_products: list[TopProductPointRead]
    low_stock_products: list[StockAlertItemRead]
    out_of_stock_products: list[StockAlertItemRead]
    slow_moving_products: list[SlowMovingProductRead]
    restock_recommendations: list[RestockRuleRecommendationRead]

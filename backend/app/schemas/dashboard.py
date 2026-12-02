import uuid

from app.schemas.common import CamelModel, Money


class DashboardSummaryRead(CamelModel):
    total_revenue: Money
    gross_profit: Money
    profit_margin_percent: float
    total_transactions: int
    average_order_value: Money
    low_stock_count: int
    out_of_stock_count: int
    profit_note: str = "Gross profit equals net pre-tax sales minus historical purchase cost (excluding operating expenses)."


class RevenueTrendPointRead(CamelModel):
    date_key: str
    label: str
    revenue: Money
    profit: Money
    transactions: int


class CategorySalesPointRead(CamelModel):
    category: str
    revenue: Money
    units_sold: int


class TopProductPointRead(CamelModel):
    product_id: uuid.UUID
    product_name: str
    sku: str
    category: str
    units_sold: int
    revenue: Money

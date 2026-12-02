import uuid
from decimal import Decimal

from app.schemas.common import CamelModel, Money


class DashboardSummaryRead(CamelModel):
    total_revenue: Money
    tax_collected: Money = Decimal("0.00")
    gross_profit: Money | None = None
    profit_margin_percent: float | None = None
    total_transactions: int
    average_order_value: Money
    low_stock_count: int
    out_of_stock_count: int
    profit_note: str = "Revenue and gross profit exclude GST/tax collected; gross profit equals net pre-tax sales minus historical purchase cost."


class RevenueTrendPointRead(CamelModel):
    date_key: str
    label: str
    revenue: Money
    profit: Money | None = None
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

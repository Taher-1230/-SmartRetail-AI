from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.database import run_in_write_transaction
from app.dependencies.auth import revalidate_actor
from app.models.finance import Customer, FinancialSettings
from app.models.pricing import ProductPriceTier
from app.models.product import Product
from app.models.store_setting import StoreSetting
from app.models.user import User
from app.schemas.pricing import PriceSource, PriceTier, ProductPricing
from app.schemas.sale import SaleCreateRequest
from app.utils.errors import ApiError
from app.utils.security import TokenClaims
from app.utils.tax import ComputedSaleTotals, TaxLineInput, compute_sale_totals


@dataclass(frozen=True)
class PriceLine:
    product: Product
    quantity: int
    discount: Decimal
    override: Decimal | None


@dataclass(frozen=True)
class SelectedPrice:
    value: Decimal
    source: PriceSource


def get_pricing(db: Session, product_id: UUID) -> ProductPricing:
    product = db.get(Product, product_id)
    if product is None:
        raise ApiError(404, "Product not found.", "PRODUCT_NOT_FOUND")
    tiers = db.scalars(select(ProductPriceTier).where(
        ProductPriceTier.product_id == product_id,
    ).order_by(ProductPriceTier.minimum_quantity))
    return ProductPricing(
        mrp=product.mrp, wholesale_price=product.wholesale_price,
        wholesale_min_quantity=product.wholesale_min_quantity,
        tiers=[PriceTier.model_validate(tier) for tier in tiers],
    )


def save_pricing(db: Session, product_id: UUID, payload: ProductPricing, *, claims: TokenClaims) -> ProductPricing:
    def save(tx: Session) -> None:
        revalidate_actor(tx, claims=claims, require_admin=True)
        product = tx.get(Product, product_id, with_for_update=True, populate_existing=True)
        if product is None:
            raise ApiError(404, "Product not found.", "PRODUCT_NOT_FOUND")
        if payload.mrp and product.selling_price > payload.mrp:
            raise ApiError(422, "MRP must cover the active retail price.", "MRP_LIMIT")
        product.mrp = payload.mrp
        product.wholesale_price = payload.wholesale_price
        product.wholesale_min_quantity = payload.wholesale_min_quantity
        tx.execute(delete(ProductPriceTier).where(ProductPriceTier.product_id == product.id))
        tx.add_all([ProductPriceTier(product_id=product.id, **tier.model_dump()) for tier in payload.tiers])

    run_in_write_transaction(db, save)
    return get_pricing(db, product_id)


def select_price(db: Session, item: PriceLine, customer: Customer | None) -> SelectedPrice:
    if item.override is not None:
        return SelectedPrice(item.override, "OVERRIDE")
    if customer is not None and customer.customer_type == "WHOLESALE":
        tier = db.scalar(select(ProductPriceTier).where(
            ProductPriceTier.product_id == item.product.id, ProductPriceTier.minimum_quantity <= item.quantity,
        ).order_by(ProductPriceTier.minimum_quantity.desc()).limit(1))
        if tier:
            return SelectedPrice(tier.unit_price, "TIER")
        if item.product.wholesale_price is not None and item.quantity >= item.product.wholesale_min_quantity:
            return SelectedPrice(item.product.wholesale_price, "WHOLESALE")
    return SelectedPrice(item.product.selling_price, "RETAIL")


def compute_pricing(
    db: Session, payload: SaleCreateRequest, items: Sequence[PriceLine], customer: Customer | None,
    store: StoreSetting, actor: User, settings: FinancialSettings, *, preview: bool = False,
) -> tuple[ComputedSaleTotals, list[SelectedPrice], bool]:
    if any(item.override is not None for item in items):
        if actor.role != "admin" or not payload.pricing_approval_reason:
            raise ApiError(403, "An administrator must provide a reason to override prices.", "PRICE_OVERRIDE_FORBIDDEN")
    prices = [select_price(db, item, customer) for item in items]
    tax_inputs = [
        TaxLineInput(
            unit_selling_price=price.value, unit_purchase_cost=item.product.purchase_price_exact or item.product.purchase_price,
            quantity=item.quantity, discount_percent=item.discount, tax_rate=item.product.tax_rate,
            tax_mode="INCLUSIVE" if (item.product.tax_mode_override or store.tax_pricing_mode) == "INCLUSIVE" else "EXCLUSIVE",
        ) for item, price in zip(items, prices)
    ]
    try:
        computed = compute_sale_totals(
            tax_inputs, is_gst_registered=bool(store.is_gst_registered), discount_mode=payload.discount_mode,
            extra_discount_value=payload.extra_discount_amount, tax_supply_type=payload.tax_supply_type,
        )
    except ValueError as exc:
        raise ApiError(400, str(exc), "EXCESSIVE_DISCOUNT") from exc
    if actor.role != "admin":
        limit = settings.employee_discount_limit_percent
        if any(item.discount > limit for item in items) or computed.discount_total * 100 > computed.subtotal * limit:
            raise ApiError(403, "The discount exceeds the employee limit.", "DISCOUNT_LIMIT")
    below_cost = False
    for item, line in zip(items, computed.lines):
        if item.product.mrp is not None and line.line_total > item.product.mrp * item.quantity:
            raise ApiError(422, f'The effective price of "{item.product.name}" exceeds MRP.', "MRP_LIMIT")
        below_cost |= line.taxable_value < line.total_cost
    if below_cost and not preview and (actor.role != "admin" or not payload.pricing_approval_reason):
        raise ApiError(409, "Selling below cost requires an administrator's reason.", "BELOW_COST_APPROVAL")
    return computed, prices, below_cost

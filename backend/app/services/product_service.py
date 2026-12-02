import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.models.category import Category
from app.models.product import Product
from app.schemas.product import ProductCreateRequest, ProductRead, ProductUpdateRequest
from app.services import counter_service, store_setting_service
from app.utils.errors import ApiError


def to_product_read(product: Product, *, include_cost: bool = True) -> ProductRead:
    category_name = product.category.name if product.category is not None else ""
    return ProductRead(
        id=product.id,
        name=product.name,
        sku=product.sku,
        barcode=product.barcode,
        barcode_source=product.barcode_source,  # type: ignore[arg-type]
        category_id=product.category_id,
        category=category_name,
        brand=product.brand,
        colour=product.colour,
        size=product.size,
        hsn_code=product.hsn_code,
        tax_rate=product.tax_rate,
        tax_mode_override=product.tax_mode_override,  # type: ignore[arg-type]
        image_url=product.image_url,
        purchase_price=product.purchase_price if include_cost else None,
        selling_price=product.selling_price,
        stock_quantity=product.stock_quantity,
        reorder_threshold=product.reorder_threshold,
        is_active=product.is_active,
        is_demo=product.is_demo,
        created_at=product.created_at,
        updated_at=product.updated_at,
    )


def list_products(
    db: Session,
    *,
    q: str | None = None,
    category_id: uuid.UUID | None = None,
    category_name: str | None = None,
    stock_status: str | None = None,
    include_inactive: bool = False,
    include_cost: bool = True,
) -> list[ProductRead]:
    stmt = select(Product).options(joinedload(Product.category)).join(Category)

    if not include_inactive:
        stmt = stmt.where(Product.is_active.is_(True))

    if q and q.strip():
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Product.name.ilike(pattern),
                Product.sku.ilike(pattern),
                Product.barcode.ilike(pattern),
                Product.brand.ilike(pattern),
                Product.hsn_code.ilike(pattern),
            )
        )

    if category_id is not None:
        stmt = stmt.where(Product.category_id == category_id)
    elif category_name and category_name.strip() and category_name != "all":
        stmt = stmt.where(func.lower(Category.name) == category_name.strip().lower())

    if stock_status == "out_of_stock":
        stmt = stmt.where(Product.stock_quantity == 0)
    elif stock_status == "low_stock":
        stmt = stmt.where(Product.stock_quantity > 0, Product.stock_quantity <= Product.reorder_threshold)
    elif stock_status == "in_stock":
        stmt = stmt.where(Product.stock_quantity > Product.reorder_threshold)

    stmt = stmt.order_by(Product.created_at.desc(), Product.name.asc())
    products = db.scalars(stmt).unique().all()
    return [to_product_read(p, include_cost=include_cost) for p in products]


def get_product_or_404(db: Session, product_id: uuid.UUID) -> Product:
    stmt = select(Product).options(joinedload(Product.category)).where(Product.id == product_id)
    product = db.scalar(stmt)
    if product is None:
        raise ApiError(404, "Product not found.", "PRODUCT_NOT_FOUND")
    return product


def get_product_by_barcode_or_404(db: Session, code: str) -> Product:
    cleaned = code.strip()
    stmt = (
        select(Product)
        .options(joinedload(Product.category))
        .where(
            Product.is_active.is_(True),
            or_(
                func.upper(Product.barcode) == cleaned.upper(),
                func.lower(Product.sku) == cleaned.lower(),
            ),
        )
    )
    product = db.scalar(stmt)
    if product is None:
        raise ApiError(404, f'No active product matched "{cleaned}".', "PRODUCT_NOT_FOUND")
    return product


def generate_unique_internal_barcode(db: Session) -> str:
    store = store_setting_service.get_or_create_store_setting(db)
    barcode = counter_service.next_internal_barcode(db, store.invoice_prefix)
    db.commit()
    return barcode


def _ensure_unique_sku_and_barcode(
    db: Session,
    *,
    sku: str,
    barcode: str,
    exclude_product_id: uuid.UUID | None = None,
) -> None:
    sku_stmt = select(Product.id).where(func.lower(Product.sku) == sku.lower())
    if exclude_product_id is not None:
        sku_stmt = sku_stmt.where(Product.id != exclude_product_id)
    if db.scalar(sku_stmt) is not None:
        raise ApiError(
            409,
            f'SKU "{sku}" already exists.',
            "DUPLICATE_SKU",
            [{"field": "sku", "message": f'SKU "{sku}" already exists.'}],
        )

    barcode_stmt = select(Product.id).where(func.upper(Product.barcode) == barcode.upper())
    if exclude_product_id is not None:
        barcode_stmt = barcode_stmt.where(Product.id != exclude_product_id)
    if db.scalar(barcode_stmt) is not None:
        raise ApiError(
            409,
            f'Barcode "{barcode}" is already assigned.',
            "DUPLICATE_BARCODE",
            [{"field": "barcode", "message": f'Barcode "{barcode}" is already assigned.'}],
        )


def create_product(db: Session, payload: ProductCreateRequest) -> ProductRead:
    category = db.get(Category, payload.category_id)
    if category is None:
        raise ApiError(404, "Category not found.", "CATEGORY_NOT_FOUND")

    _ensure_unique_sku_and_barcode(db, sku=payload.sku, barcode=payload.barcode)

    product = Product(
        name=payload.name,
        sku=payload.sku,
        barcode=payload.barcode,
        barcode_source=payload.barcode_source,
        category_id=payload.category_id,
        brand=payload.brand,
        colour=payload.colour,
        size=payload.size,
        hsn_code=payload.hsn_code,
        tax_rate=payload.tax_rate,
        tax_mode_override=payload.tax_mode_override,
        image_url=payload.image_url,
        purchase_price=payload.purchase_price,
        selling_price=payload.selling_price,
        stock_quantity=payload.stock_quantity,
        reorder_threshold=payload.reorder_threshold,
        is_active=True,
        is_demo=False,
    )
    db.add(product)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ApiError(409, "Product SKU or barcode conflict.", "DUPLICATE_PRODUCT") from exc

    db.refresh(product)
    product.category = category
    return to_product_read(product)


def update_product(
    db: Session,
    product_id: uuid.UUID,
    payload: ProductUpdateRequest,
    *,
    is_admin: bool,
) -> ProductRead:
    product = get_product_or_404(db, product_id)
    updates = payload.model_dump(exclude_unset=True)

    sensitive_fields = {
        "purchase_price",
        "selling_price",
        "is_active",
        "tax_rate",
        "tax_mode_override",
        "hsn_code",
    }
    if not is_admin and any(field in updates for field in sensitive_fields):
        raise ApiError(
            403,
            "Only admins can modify product pricing, tax configuration, or activation status.",
            "FORBIDDEN",
        )

    if "category_id" in updates and updates["category_id"] is not None:
        category = db.get(Category, updates["category_id"])
        if category is None:
            raise ApiError(404, "Category not found.", "CATEGORY_NOT_FOUND")

    next_sku = updates.get("sku", product.sku)
    next_barcode = updates.get("barcode", product.barcode)
    _ensure_unique_sku_and_barcode(
        db,
        sku=next_sku,
        barcode=next_barcode,
        exclude_product_id=product.id,
    )

    next_purchase = updates.get("purchase_price", product.purchase_price)
    next_selling = updates.get("selling_price", product.selling_price)
    if next_selling < next_purchase:
        raise ApiError(
            422,
            "Selling price must be at least equal to purchase price.",
            "INVALID_PRICING",
            [
                {
                    "field": "sellingPrice",
                    "message": "Selling price must be at least equal to purchase price.",
                }
            ],
        )

    for key, value in updates.items():
        if isinstance(value, str):
            value = value.strip()
        setattr(product, key, value)

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ApiError(409, "Product update violated uniqueness or pricing constraints.", "CONFLICT") from exc

    refreshed = get_product_or_404(db, product.id)
    return to_product_read(refreshed, include_cost=is_admin)


def deactivate_product(db: Session, product_id: uuid.UUID) -> ProductRead:
    product = get_product_or_404(db, product_id)
    product.is_active = False
    db.commit()
    refreshed = get_product_or_404(db, product.id)
    return to_product_read(refreshed, include_cost=True)

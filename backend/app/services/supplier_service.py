import uuid

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.purchase import Purchase
from app.models.supplier import Supplier
from app.schemas.supplier import SupplierCreateRequest, SupplierRead, SupplierUpdateRequest
from app.utils.errors import ApiError


def to_supplier_read(supplier: Supplier, purchase_count: int = 0) -> SupplierRead:
    return SupplierRead(
        id=supplier.id,
        name=supplier.name,
        contact_person=supplier.contact_person,
        phone=supplier.phone,
        email=supplier.email,
        address=supplier.address,
        gstin=supplier.gstin,
        is_active=supplier.is_active,
        purchase_count=purchase_count,
        created_at=supplier.created_at,
        updated_at=supplier.updated_at,
    )


def list_suppliers(db: Session, *, include_inactive: bool = False) -> list[SupplierRead]:
    stmt = select(Supplier).order_by(Supplier.name.asc())
    if not include_inactive:
        stmt = stmt.where(Supplier.is_active.is_(True))
    suppliers = db.scalars(stmt).all()

    counts = dict(
        db.execute(select(Purchase.supplier_id, func.count(Purchase.id)).group_by(Purchase.supplier_id)).all()
    )
    return [to_supplier_read(s, int(counts.get(s.id, 0))) for s in suppliers]


def create_supplier(db: Session, payload: SupplierCreateRequest) -> SupplierRead:
    dup = db.scalar(select(Supplier.id).where(func.lower(Supplier.name) == payload.name.lower()))
    if dup is not None:
        raise ApiError(409, f'Supplier "{payload.name}" already exists.', "DUPLICATE_SUPPLIER")

    sup = Supplier(
        name=payload.name,
        contact_person=payload.contact_person,
        phone=payload.phone,
        email=str(payload.email) if payload.email else None,
        address=payload.address,
        gstin=payload.gstin,
        is_active=True,
    )
    db.add(sup)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ApiError(409, "Supplier name conflict.", "DUPLICATE_SUPPLIER") from exc
    db.refresh(sup)
    return to_supplier_read(sup, 0)


def update_supplier(db: Session, supplier_id: uuid.UUID, payload: SupplierUpdateRequest) -> SupplierRead:
    sup = db.get(Supplier, supplier_id)
    if sup is None:
        raise ApiError(404, "Supplier not found.", "SUPPLIER_NOT_FOUND")

    updates = payload.model_dump(exclude_unset=True)
    if "name" in updates and updates["name"]:
        next_name = updates["name"].strip()
        dup = db.scalar(
            select(Supplier.id).where(
                func.lower(Supplier.name) == next_name.lower(),
                Supplier.id != sup.id,
            )
        )
        if dup is not None:
            raise ApiError(409, f'Supplier "{next_name}" already exists.', "DUPLICATE_SUPPLIER")
        updates["name"] = next_name

    for k, v in updates.items():
        if isinstance(v, str):
            v = v.strip()
        setattr(sup, k, v)

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ApiError(409, "Supplier update conflict.", "CONFLICT") from exc
    db.refresh(sup)
    count = int(db.scalar(select(func.count(Purchase.id)).where(Purchase.supplier_id == sup.id)) or 0)
    return to_supplier_read(sup, count)

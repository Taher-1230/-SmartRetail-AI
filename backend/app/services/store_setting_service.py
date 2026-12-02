"""Database-backed singleton store settings service."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.store_setting import StoreSetting
from app.models.user import User
from app.schemas.store_setting import StoreSettingRead, StoreSettingUpdateRequest


def get_or_create_store_setting(db: Session) -> StoreSetting:
    """Return the singleton StoreSetting row, creating the neutral Janta Creation baseline if absent."""
    row = db.scalar(select(StoreSetting).where(StoreSetting.singleton_key == 1))
    if row is None:
        row = StoreSetting(
            singleton_key=1,
            store_name="Janta Creation",
            owner_name="",
            logo_data_url=None,
            address="",
            city_state_pin="",
            phone="",
            email="",
            is_gst_registered=False,
            gstin=None,
            store_state_code="",
            invoice_prefix="JC",
            currency_code="INR",
            currency_symbol="₹",
            tax_pricing_mode="EXCLUSIVE",
            default_tax_rate=0,
            default_printer_format="80MM",
            default_reorder_threshold=5,
            invoice_footer="",
            return_policy="",
        )
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


def to_store_setting_read(row: StoreSetting) -> StoreSettingRead:
    return StoreSettingRead.model_validate(row)


def update_store_setting(
    db: Session,
    payload: StoreSettingUpdateRequest,
    actor: User,
) -> StoreSettingRead:
    row = get_or_create_store_setting(db)
    for field, val in payload.model_dump().items():
        setattr(row, field, val)
    row.currency_code = "INR"
    row.currency_symbol = "₹"
    row.updated_by_id = actor.id
    db.commit()
    db.refresh(row)
    return to_store_setting_read(row)

"""Database-backed singleton store settings service."""
from decimal import Decimal
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import run_in_write_transaction
from app.dependencies.auth import revalidate_actor
from app.models.store_setting import StoreSetting
from app.models.user import User
from app.schemas.store_setting import StoreSettingRead, StoreSettingUpdateRequest
from app.utils.security import TokenClaims


def get_or_create_store_setting(db: Session) -> StoreSetting:
    """Return the singleton StoreSetting row, creating a clean neutral baseline if absent.

    When called inside an already-open write transaction, flushes rather than committing prematurely.
    """
    row = db.scalar(select(StoreSetting).where(StoreSetting.singleton_key == 1))
    if row is None:
        settings = get_settings()
        is_demo = settings.active_env == "demo"
        row = StoreSetting(
            singleton_key=1,
            setup_completed=False,
            setup_mode="DEMO" if is_demo else "PRODUCTION",
            db_instance_id=uuid.uuid4(),
            store_name="Janta Creation",
            owner_name="",
            logo_data_url=None,
            address="",
            city_state_pin="",
            state_name="",
            phone="",
            email="",
            is_gst_registered=False,
            gstin=None,
            store_state_code="",
            invoice_prefix="JC",
            currency_code="INR",
            currency_symbol="₹",
            tax_pricing_mode="EXCLUSIVE",
            default_tax_rate=Decimal("0.00"),
            default_printer_format="80MM",
            default_barcode_size="40x25",
            default_reorder_threshold=5,
            invoice_footer="",
            return_policy="",
            auto_backup_enabled=True,
            backup_retention_count=14,
            custom_backup_dir=None,
        )
        db.add(row)
        if db.in_transaction():
            db.flush()
        else:
            db.commit()
            db.refresh(row)
    return row


def to_store_setting_read(row: StoreSetting) -> StoreSettingRead:
    return StoreSettingRead.model_validate(row)


def update_store_setting(
    db: Session,
    payload: StoreSettingUpdateRequest,
    actor: User | None = None,
    *,
    claims: TokenClaims | None = None,
) -> StoreSettingRead:
    def _op(tx_db: Session) -> uuid.UUID:
        admin_user = revalidate_actor(tx_db, claims=claims, actor=actor, require_admin=True)
        row = get_or_create_store_setting(tx_db)
        for field, val in payload.model_dump().items():
            setattr(row, field, val)
        row.currency_code = "INR"
        row.currency_symbol = "₹"
        row.updated_by_id = admin_user.id
        tx_db.flush()
        return row.id

    row_id = run_in_write_transaction(db, _op)
    refreshed = db.get(StoreSetting, row_id, populate_existing=True)
    assert refreshed is not None
    return to_store_setting_read(refreshed)

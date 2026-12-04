import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.utils.money import ExactRate


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class StoreSetting(Base):
    """Singleton database-backed store profile, onboarding state, tax & backup preferences."""

    __tablename__ = "store_settings"
    __table_args__ = (
        CheckConstraint("singleton_key = 1", name="ck_store_settings_singleton"),
        CheckConstraint(
            "tax_pricing_mode IN ('EXCLUSIVE', 'INCLUSIVE')",
            name="ck_store_settings_tax_pricing_mode",
        ),
        CheckConstraint("default_tax_rate >= 0", name="ck_store_settings_tax_rate_non_negative"),
        CheckConstraint(
            "default_printer_format IN ('A4', '80MM', '58MM')",
            name="ck_store_settings_printer_format",
        ),
        CheckConstraint(
            "default_barcode_size IN ('40x25', '50x25', 'A4')",
            name="ck_store_settings_barcode_size",
        ),
        CheckConstraint(
            "setup_mode IN ('PRODUCTION', 'DEMO')",
            name="ck_store_settings_setup_mode",
        ),
        CheckConstraint(
            "default_reorder_threshold >= 0",
            name="ck_store_settings_threshold_non_negative",
        ),
        CheckConstraint(
            "backup_retention_count >= 1 AND backup_retention_count <= 365",
            name="ck_store_settings_backup_retention_range",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    singleton_key: Mapped[int] = mapped_column(Integer, unique=True, nullable=False, default=1)
    setup_completed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    setup_mode: Mapped[str] = mapped_column(String(16), nullable=False, default="PRODUCTION")
    db_instance_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, default=uuid.uuid4)
    store_name: Mapped[str] = mapped_column(String(150), nullable=False, default="Janta Creation")
    owner_name: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    logo_data_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    address: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    city_state_pin: Mapped[str] = mapped_column(String(150), nullable=False, default="")
    state_name: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    phone: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    email: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    is_gst_registered: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    gstin: Mapped[str | None] = mapped_column(String(20), nullable=True)
    store_state_code: Mapped[str] = mapped_column(String(4), nullable=False, default="")
    invoice_prefix: Mapped[str] = mapped_column(String(16), nullable=False, default="JC")
    currency_code: Mapped[str] = mapped_column(String(8), nullable=False, default="INR")
    currency_symbol: Mapped[str] = mapped_column(String(8), nullable=False, default="₹")
    tax_pricing_mode: Mapped[str] = mapped_column(String(16), nullable=False, default="EXCLUSIVE")
    default_tax_rate: Mapped[Decimal] = mapped_column(
        ExactRate(), nullable=False, default=Decimal("0.00")
    )
    default_printer_format: Mapped[str] = mapped_column(String(16), nullable=False, default="80MM")
    default_barcode_size: Mapped[str] = mapped_column(String(16), nullable=False, default="40x25")
    default_reorder_threshold: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    invoice_footer: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    return_policy: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    auto_backup_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    backup_retention_count: Mapped[int] = mapped_column(Integer, nullable=False, default=14)
    custom_backup_dir: Mapped[str | None] = mapped_column(String(500), nullable=True)
    last_backup_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

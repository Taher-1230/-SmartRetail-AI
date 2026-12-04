"""Atomic first-time business onboarding service for desktop SQLite and fresh setups."""

from datetime import datetime, timezone
from decimal import Decimal
import uuid

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import resolve_sqlite_db_path_from_url, run_in_write_transaction
from app.models import StoreSetting, User
from app.schemas.auth import UserRead
from app.schemas.setup_backup import SetupCompleteRequest, SetupCompleteResponse
from app.schemas.store_setting import StoreSettingRead
from app.utils.app_paths import read_db_state, resolve_app_data_paths, write_db_state
from app.utils.errors import ApiError
from app.utils.security import generate_recovery_code, hash_password, hash_recovery_code


def complete_first_time_setup(
    db: Session,
    payload: SetupCompleteRequest,
) -> tuple[SetupCompleteResponse, User]:
    """Atomically initialize shop profile and initial administrator account once."""
    settings = get_settings()
    paths = resolve_app_data_paths(
        app_env=settings.app_env,
        desktop_mode=settings.desktop_mode,
        explicit_root=settings.desktop_data_dir,
        active_env=settings.active_env,
    )
    sentinel = read_db_state(paths)
    db_file = resolve_sqlite_db_path_from_url(str(db.get_bind().url))

    admin_email_norm = payload.admin_email.strip().lower()
    raw_recovery_code = generate_recovery_code()
    password_hash = hash_password(payload.admin_password)
    recovery_hash = hash_recovery_code(raw_recovery_code)
    now = datetime.now(timezone.utc)

    def _op(tx_db: Session) -> tuple[uuid.UUID, uuid.UUID, str | None]:
        existing_admin = tx_db.scalar(select(User.id).where(User.role == "admin").limit(1))
        store_stmt = select(StoreSetting).where(StoreSetting.singleton_key == 1).execution_options(
            populate_existing=True
        )
        if tx_db.get_bind().dialect.name == "postgresql":
            store_stmt = store_stmt.with_for_update()
        store = tx_db.scalar(store_stmt)

        if existing_admin is not None or (store is not None and store.setup_completed):
            raise ApiError(
                409,
                "Initial setup has already been completed on this database.",
                "SETUP_ALREADY_COMPLETED",
            )

        if db_file is not None and bool(sentinel.get("initialized")) and settings.active_env == "production":
            # Do not overwrite an initialized production sentinel silently
            raise ApiError(
                409,
                "Database initialization sentinel indicates an existing setup. Use backup restore if recovering.",
                "SENTINEL_CONFLICT",
            )

        if store is None:
            store = StoreSetting(singleton_key=1, db_instance_id=uuid.uuid4())
            tx_db.add(store)

        store.setup_completed = True
        store.setup_mode = "DEMO" if settings.active_env == "demo" else payload.setup_mode
        store.store_name = payload.store_name
        store.owner_name = payload.owner_name
        store.address = payload.address
        store.city_state_pin = payload.city_state_pin
        store.state_name = payload.state_name
        store.phone = payload.phone
        store.email = str(payload.email) if payload.email else ""
        store.logo_data_url = payload.logo_data_url
        store.is_gst_registered = bool(payload.is_gst_registered)
        store.gstin = payload.gstin if payload.is_gst_registered else None
        store.store_state_code = payload.store_state_code
        store.invoice_prefix = payload.invoice_prefix
        store.currency_code = "INR"
        store.currency_symbol = "₹"
        store.tax_pricing_mode = "EXCLUSIVE"
        store.default_tax_rate = Decimal("0.00")
        store.default_printer_format = payload.default_printer_format
        store.default_barcode_size = payload.default_barcode_size
        store.invoice_footer = payload.invoice_footer
        store.return_policy = payload.return_policy
        store.auto_backup_enabled = payload.auto_backup_enabled
        store.backup_retention_count = payload.backup_retention_count
        store.custom_backup_dir = (payload.custom_backup_dir or "").strip() or None

        dup_email = tx_db.scalar(
            select(User.id).where(func.lower(User.email) == admin_email_norm).limit(1)
        )
        if dup_email is not None:
            raise ApiError(409, "An account with this email already exists.", "DUPLICATE_EMAIL")

        admin_user = User(
            name=payload.admin_name,
            email=admin_email_norm,
            password_hash=password_hash,
            role="admin",
            is_active=True,
            is_demo=settings.active_env == "demo",
            token_version=1,
            recovery_code_hash=recovery_hash,
            recovery_code_generated_at=now,
        )
        tx_db.add(admin_user)
        tx_db.flush()

        store.updated_by_id = admin_user.id
        tx_db.flush()

        schema_ver = None
        try:
            schema_ver = tx_db.execute(text("SELECT version_num FROM alembic_version LIMIT 1")).scalar()
        except Exception:
            pass
        return store.id, admin_user.id, str(schema_ver) if schema_ver else None

    store_id, admin_id, schema_ver = run_in_write_transaction(db, _op)

    store_row = db.get(StoreSetting, store_id, populate_existing=True)
    admin_row = db.get(User, admin_id, populate_existing=True)
    assert store_row is not None and admin_row is not None

    if db_file is not None:
        write_db_state(
            paths,
            initialized=True,
            schema_version=schema_ver,
            db_instance_id=str(store_row.db_instance_id),
            mode=settings.active_env,
        )

    resp = SetupCompleteResponse(
        store_settings=StoreSettingRead.model_validate(store_row),
        admin_user=UserRead.model_validate(admin_row),
        recovery_code=raw_recovery_code,
        warning=(
            "Save this one-time recovery code securely outside the software. "
            "Losing both your password and this recovery code prevents offline admin recovery."
        ),
    )
    return resp, admin_row

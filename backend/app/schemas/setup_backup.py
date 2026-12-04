"""Pydantic schemas for offline bootstrap status, first-time setup, password recovery, and backups."""

from datetime import datetime
from typing import Literal
import uuid

from pydantic import EmailStr, Field, field_validator, model_validator

from app.schemas.auth import UserRead
from app.schemas.common import CamelModel
from app.schemas.store_setting import GSTIN_PATTERN, PREFIX_PATTERN, StoreSettingRead
from app.utils.image_validation import validate_store_logo


class RecoverableBackupSummary(CamelModel):
    backup_id: str
    filename: str
    file_path: str
    created_at: str
    trigger_type: str
    environment: Literal["production", "demo"]
    schema_version: str | None
    sha256: str
    size_bytes: int
    checksum_valid: bool = True


class SystemStatusRead(CamelModel):
    mode: Literal["desktop", "web"]
    active_environment: Literal["production", "demo"]
    database_dialect: str
    database_status: Literal["ready", "needs_setup", "recovery_required", "unconfigured", "maintenance"]
    setup_completed: bool
    has_admin: bool
    schema_version: str | None = None
    db_path: str | None = None
    error_code: str | None = None
    message: str | None = None
    recovery_enabled: bool = False
    recoverable_backups: list[RecoverableBackupSummary] = Field(default_factory=list)


class SetupCompleteRequest(CamelModel):
    setup_mode: Literal["PRODUCTION", "DEMO"] = "PRODUCTION"
    store_name: str = Field(min_length=2, max_length=150)
    owner_name: str = Field(default="", max_length=120)
    address: str = Field(default="", max_length=300)
    city_state_pin: str = Field(default="", max_length=150)
    state_name: str = Field(default="", max_length=80)
    phone: str = Field(default="", max_length=40)
    email: EmailStr | Literal[""] = ""
    logo_data_url: str | None = None
    is_gst_registered: bool = False
    gstin: str | None = Field(default=None, max_length=20)
    store_state_code: str = Field(default="", max_length=4)
    invoice_prefix: str = Field(default="JC", min_length=2, max_length=10)
    default_printer_format: Literal["A4", "80MM", "58MM"] = "80MM"
    default_barcode_size: Literal["40x25", "50x25", "A4"] = "40x25"
    invoice_footer: str = Field(default="", max_length=300)
    return_policy: str = Field(default="", max_length=500)
    auto_backup_enabled: bool = True
    backup_retention_count: int = Field(default=14, ge=1, le=365)
    custom_backup_dir: str | None = Field(default=None, max_length=500)

    admin_name: str = Field(min_length=2, max_length=120)
    admin_email: EmailStr
    admin_password: str = Field(min_length=8, max_length=128)
    confirm_password: str = Field(min_length=8, max_length=128)

    @field_validator("store_name", "admin_name")
    @classmethod
    def clean_required_names(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Must be at least 2 characters.")
        return cleaned

    @field_validator(
        "owner_name",
        "address",
        "city_state_pin",
        "state_name",
        "phone",
        "store_state_code",
        "invoice_footer",
        "return_policy",
    )
    @classmethod
    def strip_optional_fields(cls, value: str) -> str:
        return value.strip()

    @field_validator("invoice_prefix")
    @classmethod
    def clean_prefix(cls, value: str) -> str:
        cleaned = value.strip().upper()
        if not PREFIX_PATTERN.match(cleaned):
            raise ValueError("Invoice prefix must be 2-10 alphanumeric characters.")
        return cleaned

    @field_validator("logo_data_url")
    @classmethod
    def check_logo(cls, value: str | None) -> str | None:
        return validate_store_logo(value)

    @model_validator(mode="after")
    def check_passwords_and_gst(self) -> "SetupCompleteRequest":
        if self.admin_password != self.confirm_password:
            raise ValueError("Passwords do not match.")
        if not self.admin_password.strip():
            raise ValueError("Password cannot be blank.")

        raw_gstin = (self.gstin or "").strip().upper()
        if self.is_gst_registered:
            if not raw_gstin or not GSTIN_PATTERN.match(raw_gstin):
                raise ValueError(
                    "A valid 15-character GSTIN is required when GST registration is enabled."
                )
            self.gstin = raw_gstin
            if not self.store_state_code:
                self.store_state_code = raw_gstin[:2]
        else:
            self.gstin = raw_gstin or None
        return self


class SetupCompleteResponse(CamelModel):
    store_settings: StoreSettingRead
    admin_user: UserRead
    recovery_code: str
    warning: str


class ChangePasswordRequest(CamelModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)
    confirm_password: str = Field(min_length=8, max_length=128)

    @model_validator(mode="after")
    def validate_match(self) -> "ChangePasswordRequest":
        if self.new_password != self.confirm_password:
            raise ValueError("New passwords do not match.")
        if not self.new_password.strip():
            raise ValueError("Password cannot be blank.")
        return self


class RecoverPasswordRequest(CamelModel):
    email: EmailStr
    recovery_code: str = Field(min_length=8, max_length=64)
    new_password: str = Field(min_length=8, max_length=128)
    confirm_password: str = Field(min_length=8, max_length=128)

    @model_validator(mode="after")
    def validate_match(self) -> "RecoverPasswordRequest":
        if self.new_password != self.confirm_password:
            raise ValueError("New passwords do not match.")
        if not self.new_password.strip():
            raise ValueError("Password cannot be blank.")
        return self


class RecoveryCodeResponse(CamelModel):
    message: str
    recovery_code: str
    warning: str


class BackupCreateRequest(CamelModel):
    trigger_type: Literal["MANUAL", "AUTO_DAILY", "CATCH_UP"] = "MANUAL"
    external_dir: str | None = Field(default=None, max_length=500)


class BackupRecordRead(CamelModel):
    backup_id: str
    filename: str
    file_path: str
    external_copy_path: str | None = None
    created_at: str
    trigger_type: str
    environment: Literal["production", "demo"]
    schema_version: str | None
    db_instance_id: str | None = None
    sha256: str
    size_bytes: int
    record_counts: dict[str, int] = Field(default_factory=dict)
    checksum_valid: bool = True


class BackupVerifyRequest(CamelModel):
    file_path: str = Field(min_length=1, max_length=600)


class BackupVerifyResponse(CamelModel):
    valid: bool
    environment: str | None = None
    schema_version: str | None = None
    db_instance_id: str | None = None
    same_database_instance: bool = False
    sha256: str
    record_counts: dict[str, int] = Field(default_factory=dict)
    errors: list[str] = Field(default_factory=list)


class BackupRestoreRequest(CamelModel):
    file_path: str = Field(min_length=1, max_length=600)
    confirmation_text: str = Field(min_length=1, max_length=32)
    allow_different_instance: bool = False


class BackupRestoreResponse(CamelModel):
    restored: bool
    safety_backup_path: str
    restored_from: str
    schema_version: str | None
    record_counts: dict[str, int] = Field(default_factory=dict)
    message: str
    requires_relogin: bool = True


class BackupListResponse(CamelModel):
    items: list[BackupRecordRead]
    last_backup_at: datetime | None = None
    auto_backup_enabled: bool = True
    backup_retention_count: int = 14
    custom_backup_dir: str | None = None

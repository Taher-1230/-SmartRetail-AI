"""Secure administrator password reset utility for SmartRetail AI.

Uses the configured PostgreSQL database connection via app.database, verifies that
the target administrator account exists, validates the new password against the
application's password constraints (8-128 characters), hashes it with Argon2
(app.utils.security.hash_password), and updates only that administrator's password.

Note on session invalidation:
SmartRetail AI issues stateless JWT access tokens (stored in an HttpOnly cookie)
without a server-side session store or token version table, so existing tokens
cannot be revoked server-side without schema changes and expire at their configured TTL.
"""
import getpass
import sys
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.database import DatabaseConfigurationError, get_session_factory  # noqa: E402
from app.models.user import User  # noqa: E402
from app.utils.security import hash_password  # noqa: E402

MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 128


def validate_password(password: str, confirm_password: str) -> str | None:
    """Validate password confirmation and application password length rules."""
    if password != confirm_password:
        return "Passwords do not match."
    if not password.strip():
        return "Password cannot be blank or whitespace only."
    if len(password) < MIN_PASSWORD_LENGTH:
        return f"Password must be at least {MIN_PASSWORD_LENGTH} characters."
    if len(password) > MAX_PASSWORD_LENGTH:
        return f"Password must not exceed {MAX_PASSWORD_LENGTH} characters."
    return None


def find_active_admin(db: Session, email: str) -> User:
    """Validate email format and return the active admin account, or raise a descriptive error."""
    normalized_email = email.strip().lower()
    if "@" not in normalized_email or "." not in normalized_email.split("@")[-1]:
        raise ValueError("Please enter a valid email address.")

    user = db.scalar(select(User).where(func.lower(User.email) == normalized_email))
    if user is None:
        raise LookupError("No account found for the provided email address.")
    if user.role != "admin":
        raise PermissionError("The specified account does not have the admin role.")
    if not user.is_active:
        raise PermissionError("The specified admin account is inactive.")
    return user


def set_admin_password(db: Session, admin_user: User, new_password: str) -> None:
    """Hash and persist the new password for the verified admin account only."""
    admin_user.password_hash = hash_password(new_password)
    db.commit()


def main() -> int:
    email = input("Existing admin email: ").strip().lower()

    try:
        session_factory = get_session_factory()
    except DatabaseConfigurationError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 1

    with session_factory() as db:
        try:
            admin_user = find_active_admin(db, email)
        except (ValueError, LookupError, PermissionError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

        new_password = getpass.getpass(
            f"New password ({MIN_PASSWORD_LENGTH}-{MAX_PASSWORD_LENGTH} chars): "
        )
        confirm_password = getpass.getpass("Confirm new password: ")

        validation_error = validate_password(new_password, confirm_password)
        if validation_error is not None:
            print(f"Error: {validation_error}", file=sys.stderr)
            return 1

        set_admin_password(db, admin_user, new_password)

    print("Administrator password updated successfully.")
    print(
        "Session note: Existing stateless JWT cookies (if any) are not tracked server-side; "
        "sign out or clear browser cookies if switching sessions immediately."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

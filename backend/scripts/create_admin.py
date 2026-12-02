"""Secure initial administrator creation script.

Reads ADMIN_NAME, ADMIN_EMAIL, and ADMIN_PASSWORD from environment variables,
or prompts interactively when any value is omitted. Never uses hardcoded passwords.
"""
import getpass
import os
import sys
from pathlib import Path

from sqlalchemy import func, select

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.database import DatabaseConfigurationError, get_session_factory  # noqa: E402
from app.models.user import User  # noqa: E402
from app.utils.security import hash_password  # noqa: E402


def main() -> int:
    name = os.environ.get("ADMIN_NAME", "").strip() or input("Admin full name: ").strip()
    email = (os.environ.get("ADMIN_EMAIL", "").strip() or input("Admin email: ").strip()).lower()
    password = os.environ.get("ADMIN_PASSWORD", "") or getpass.getpass("Admin password (min 8 chars): ")

    if len(name) < 2:
        print("Error: Admin name must be at least 2 characters.", file=sys.stderr)
        return 1
    if "@" not in email or "." not in email.split("@")[-1]:
        print("Error: Please enter a valid email address.", file=sys.stderr)
        return 1
    if len(password) < 8:
        print("Error: Password must be at least 8 characters.", file=sys.stderr)
        return 1

    try:
        session_factory = get_session_factory()
    except DatabaseConfigurationError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 1

    with session_factory() as db:
        existing = db.scalar(select(User).where(func.lower(User.email) == email))
        if existing is not None:
            print(f'User "{email}" already exists (role={existing.role}). No changes made.')
            return 0

        admin_user = User(
            name=name,
            email=email,
            password_hash=hash_password(password),
            role="admin",
            is_active=True,
            is_demo=False,
        )
        db.add(admin_user)
        db.commit()
        print(f'Created administrator account "{email}".')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

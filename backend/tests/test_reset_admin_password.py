from sqlalchemy import func, select
from sqlalchemy.orm import Session

import scripts.reset_admin_password as reset_script
from app.models.user import User
from app.utils.security import verify_password


def test_reset_admin_password_cli_updates_only_target_admin(
    db_session: Session,
    seeded_users_and_categories: dict,
    monkeypatch,
) -> None:
    admin: User = seeded_users_and_categories["admin"]
    employee: User = seeded_users_and_categories["employee"]
    orig_employee_hash = employee.password_hash

    def _fake_factory():
        def _ctx():
            class _Wrapper:
                def __enter__(self) -> Session:
                    return db_session

                def __exit__(self, *_args) -> None:
                    return None

            return _Wrapper()

        return _ctx

    monkeypatch.setattr(reset_script, "get_session_factory", _fake_factory)

    # 1. Missing admin fails cleanly without inserting a duplicate user
    monkeypatch.setattr("builtins.input", lambda _prompt="": "missing@smartretail.example")
    assert reset_script.main() == 1
    assert db_session.scalar(select(func.count(User.id))) == 2

    # 2. Non-admin account rejected
    monkeypatch.setattr("builtins.input", lambda _prompt="": "cashier@smartretail.example")
    assert reset_script.main() == 1
    assert verify_password("CashierPass123!", employee.password_hash)

    # 3. Password mismatch and short password rejected
    monkeypatch.setattr("builtins.input", lambda _prompt="": "admin@smartretail.example")
    passwords = iter(["NewStrongPass123!", "MismatchPass123!"])
    monkeypatch.setattr(reset_script.getpass, "getpass", lambda _prompt="": next(passwords))
    assert reset_script.main() == 1
    assert verify_password("AdminPass123!", admin.password_hash)

    short_passwords = iter(["short", "short"])
    monkeypatch.setattr(reset_script.getpass, "getpass", lambda _prompt="": next(short_passwords))
    assert reset_script.main() == 1
    assert verify_password("AdminPass123!", admin.password_hash)

    # 4. Valid password reset updates only the target admin's hash
    valid_passwords = iter(["ResetAdminPass#99", "ResetAdminPass#99"])
    monkeypatch.setattr(reset_script.getpass, "getpass", lambda _prompt="": next(valid_passwords))
    assert reset_script.main() == 0

    db_session.refresh(admin)
    db_session.refresh(employee)
    assert db_session.scalar(select(func.count(User.id))) == 2
    assert verify_password("ResetAdminPass#99", admin.password_hash)
    assert not verify_password("AdminPass123!", admin.password_hash)
    assert employee.password_hash == orig_employee_hash

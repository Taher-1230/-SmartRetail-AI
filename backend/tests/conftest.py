import os
import sqlite3
from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

# Ensure test settings never rely on a real .env file or touch primary DB
os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = "sqlite+pysqlite:///:memory:"
os.environ["JWT_SECRET_KEY"] = "test-only-isolated-jwt-secret-key-32bytes"
os.environ["COOKIE_SECURE"] = "false"

from app.config import get_settings  # noqa: E402
from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Category, User  # noqa: E402
from app.utils.security import hash_password  # noqa: E402

get_settings.cache_clear()
_boot_settings = get_settings()
if not _boot_settings.database_url.startswith("sqlite+pysqlite:///:memory:"):
    raise RuntimeError(
        "Refusing to run default test suite against a non-memory database URL."
    )


@event.listens_for(Engine, "connect")
def _enable_sqlite_foreign_keys(dbapi_connection, _connection_record) -> None:
    if not isinstance(dbapi_connection, sqlite3.Connection):
        return
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    get_settings.cache_clear()
    test_engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=test_engine)
    TestingSessionLocal = sessionmaker(bind=test_engine, autoflush=False, autocommit=False)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=test_engine)
        test_engine.dispose()


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture()
def seeded_users_and_categories(db_session: Session) -> dict[str, object]:
    admin = User(
        name="Test Admin",
        email="admin@smartretail.example",
        password_hash=hash_password("AdminPass123!"),
        role="admin",
        is_active=True,
    )
    employee = User(
        name="Test Cashier",
        email="cashier@smartretail.example",
        password_hash=hash_password("CashierPass123!"),
        role="employee",
        is_active=True,
    )
    cat_bags = Category(name="Travelling Bags", description="Luggage and backpacks")
    cat_decor = Category(name="Decorative Products", description="Home festive decor")

    db_session.add_all([admin, employee, cat_bags, cat_decor])
    db_session.commit()
    db_session.refresh(admin)
    db_session.refresh(employee)
    db_session.refresh(cat_bags)
    db_session.refresh(cat_decor)

    return {
        "admin": admin,
        "employee": employee,
        "cat_bags": cat_bags,
        "cat_decor": cat_decor,
    }

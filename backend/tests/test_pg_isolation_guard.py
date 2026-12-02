import pytest
from sqlalchemy import create_engine, event

from app.config import get_settings
from tests.pg_isolation import (
    assert_isolated_schema_active,
    create_isolated_pg_schema_engine,
    new_temp_schema_name,
    validate_temp_schema_name,
)


def test_pytest_suite_enforces_in_memory_sqlite_isolation() -> None:
    settings = get_settings()
    assert settings.app_env == "test"
    assert settings.database_url.startswith("sqlite+pysqlite:///:memory:")


def test_pg_schema_guard_rejects_public_and_non_tmp_schemas() -> None:
    for bad in ("public", "PUBLIC", "app_schema", "pg_catalog", "tmp_x; DROP TABLE users"):
        with pytest.raises(ValueError, match="Refusing unsafe schema"):
            validate_temp_schema_name(bad)

    generated = new_temp_schema_name("Day3 Guard")
    assert generated.startswith("tmp_day3_guard_")
    assert validate_temp_schema_name(generated) == generated

    with pytest.raises(ValueError, match="PostgreSQL URL"):
        create_isolated_pg_schema_engine("sqlite+pysqlite:///:memory:", generated)


def test_assert_isolated_schema_active_aborts_on_public(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeResult:
        def __init__(self, schema: str) -> None:
            self._schema = schema

        def scalar_one(self) -> str:
            return self._schema

    class FakeSession:
        def __init__(self, schema: str) -> None:
            self._schema = schema

        def execute(self, _stmt):  # type: ignore[no-untyped-def]
            return FakeResult(self._schema)

    with pytest.raises(RuntimeError, match="Database isolation violation"):
        assert_isolated_schema_active(FakeSession("public"), "tmp_safe_1234")  # type: ignore[arg-type]

    assert_isolated_schema_active(FakeSession("tmp_safe_1234"), "tmp_safe_1234")  # type: ignore[arg-type]
    assert callable(create_engine) and callable(event.listens_for)

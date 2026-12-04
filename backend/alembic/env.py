from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, event, pool, text

import app.models  # noqa: F401
from app.database import Base, resolve_effective_database_url

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def get_database_url() -> str:
    override_url = config.get_main_option("sqlalchemy.url")
    if override_url:
        from app.database import normalize_postgres_url

        return normalize_postgres_url(override_url)
    return resolve_effective_database_url()


def run_migrations_offline() -> None:
    url = get_database_url()
    is_sqlite = url.startswith("sqlite")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        render_as_batch=is_sqlite,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    configuration = config.get_section(config.config_ini_section, {})
    url = get_database_url()
    configuration["sqlalchemy.url"] = url
    is_sqlite = url.startswith("sqlite")
    x_args = context.get_x_argument(as_dictionary=True)
    target_schema = x_args.get("schema")

    connect_args = {}
    if url.startswith("postgresql+psycopg"):
        connect_args["prepare_threshold"] = None
    elif is_sqlite:
        connect_args["check_same_thread"] = False
        connect_args["timeout"] = 30.0

    connectable = engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
        connect_args=connect_args,
    )

    if is_sqlite:

        @event.listens_for(connectable, "connect")
        def _sqlite_connect(dbapi_conn, _conn_record) -> None:  # type: ignore[no-untyped-def]
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA trusted_schema = OFF")
            cur.execute("PRAGMA foreign_keys = ON")
            cur.execute("PRAGMA busy_timeout = 5000")
            cur.close()

    with connectable.connect() as connection:
        if target_schema and not is_sqlite:
            target_identifier = connection.dialect.identifier_preparer.quote_identifier(target_schema)
            connection.execute(text(f"SET search_path TO {target_identifier}"))
            active_schema = connection.execute(text("SELECT current_schema()")).scalar_one()
            if active_schema != target_schema:
                raise RuntimeError("Alembic could not validate the requested PostgreSQL schema.")
            connection.commit()

        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            version_table_schema=target_schema if not is_sqlite else None,
            render_as_batch=is_sqlite,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()

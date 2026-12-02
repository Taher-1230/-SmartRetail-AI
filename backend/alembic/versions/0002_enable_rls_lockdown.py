"""Enable PostgreSQL Row Level Security and revoke Supabase public API grants.

Revision ID: 0002_enable_rls_lockdown
Revises: 0001_initial_schema
Create Date: 2026-12-02 16:20:00

SmartRetail AI accesses PostgreSQL exclusively through the FastAPI backend role
(which owns these tables / has BYPASSRLS). Enabling RLS with no permissive
policies and revoking table privileges from Supabase's `anon` and `authenticated`
roles blocks unauthenticated or client-side PostgREST Data API access.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002_enable_rls_lockdown"
down_revision: Union[str, Sequence[str], None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLES = (
    "users",
    "categories",
    "products",
    "sales",
    "sale_items",
    "stock_movements",
    "alembic_version",
)
SUPABASE_API_ROLES = ("anon", "authenticated")


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    for table in TABLES:
        op.execute(sa.text(f'ALTER TABLE public."{table}" ENABLE ROW LEVEL SECURITY'))

    for role in SUPABASE_API_ROLES:
        role_exists = bind.execute(
            sa.text("SELECT 1 FROM pg_roles WHERE rolname = :role"),
            {"role": role},
        ).scalar()
        if role_exists:
            for table in TABLES:
                op.execute(sa.text(f'REVOKE ALL ON TABLE public."{table}" FROM "{role}"'))


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    for role in SUPABASE_API_ROLES:
        role_exists = bind.execute(
            sa.text("SELECT 1 FROM pg_roles WHERE rolname = :role"),
            {"role": role},
        ).scalar()
        if role_exists:
            for table in TABLES:
                op.execute(
                    sa.text(f'GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public."{table}" TO "{role}"')
                )

    for table in TABLES:
        op.execute(sa.text(f'ALTER TABLE public."{table}" DISABLE ROW LEVEL SECURITY'))

"""create_customers_table

Revision ID: 5a8ff7bcc141
Revises:
Create Date: 2026-11-30 05:22:54.032914
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "5a8ff7bcc141"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "customers",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), nullable=False, index=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("nome", sa.String(255), nullable=False),
        sa.Column("cpf_hash", sa.String(64), nullable=False),
        sa.Column("score_credito", sa.Integer(), nullable=False),
        sa.Column("renda_mensal", sa.Numeric(14, 2), nullable=False),
        sa.Column("segmento", sa.String(16), nullable=False),
        sa.Column("historico_produtos", sa.JSON(), nullable=False),
    )
    op.create_index("ix_customers_tenant_id", "customers", ["tenant_id"])


def downgrade() -> None:
    op.drop_index("ix_customers_tenant_id", table_name="customers")
    op.drop_table("customers")

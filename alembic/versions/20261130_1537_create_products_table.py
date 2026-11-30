"""create_products_table

Revision ID: 8b3c1d2e4f56
Revises: 5a8ff7bcc141
Create Date: 2026-11-30 15:37:00.000000
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "8b3c1d2e4f56"
down_revision: Union[str, None] = "5a8ff7bcc141"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "products",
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
        sa.Column("slug", sa.String(128), nullable=False),
        sa.Column("tipo", sa.String(32), nullable=False),
        sa.Column("descricao", sa.String(1024), nullable=True),
        sa.Column("eligibility_rules", sa.JSON(), nullable=False),
        sa.UniqueConstraint("tenant_id", "slug", name="uq_products_tenant_slug"),
    )


def downgrade() -> None:
    op.drop_table("products")

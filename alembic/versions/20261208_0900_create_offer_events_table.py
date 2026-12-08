"""create_offer_events_table

Revision ID: c4e7a9d1b2f3
Revises: 8b3c1d2e4f56
Create Date: 2026-12-08 09:00:00.000000
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "c4e7a9d1b2f3"
down_revision: Union[str, None] = "8b3c1d2e4f56"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "offer_events",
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
        sa.Column("customer_id", sa.String(36), nullable=False),
        sa.Column("product_id", sa.String(36), nullable=False),
        sa.Column("recommendation_id", sa.String(36), nullable=True),
        sa.Column("event_type", sa.String(16), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("channel", sa.String(32), nullable=False),
    )
    op.create_index(
        "ix_offer_events_tenant_product_type",
        "offer_events",
        ["tenant_id", "product_id", "event_type"],
    )


def downgrade() -> None:
    op.drop_index("ix_offer_events_tenant_product_type", table_name="offer_events")
    op.drop_table("offer_events")

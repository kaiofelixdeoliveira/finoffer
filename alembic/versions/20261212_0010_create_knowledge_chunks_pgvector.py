"""create_knowledge_chunks_pgvector

Revision ID: a13c0de0f001
Revises: 85d108b8e171
Create Date: 2026-12-12 00:10:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from pgvector.sqlalchemy import Vector


revision: str = 'a13c0de0f001'
down_revision: Union[str, None] = '85d108b8e171'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.create_table('knowledge_chunks',
    sa.Column('document_id', sa.Uuid(as_uuid=True, native_uuid=False), nullable=False),
    sa.Column('source', sa.String(length=255), nullable=False),
    sa.Column('position', sa.Integer(), nullable=False),
    sa.Column('content', sa.Text(), nullable=False),
    sa.Column('embedding_model', sa.String(length=64), nullable=False),
    sa.Column('embedding', Vector(384), nullable=False),
    sa.Column('id', sa.Uuid(as_uuid=True, native_uuid=False), nullable=False),
    sa.Column('tenant_id', sa.Uuid(as_uuid=True, native_uuid=False), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_knowledge_chunks_tenant_id'), 'knowledge_chunks', ['tenant_id'], unique=False)
    op.create_index('ix_knowledge_chunks_tenant_document', 'knowledge_chunks', ['tenant_id', 'document_id'], unique=False)
    op.execute(
        "CREATE INDEX ix_knowledge_chunks_embedding_hnsw ON knowledge_chunks "
        "USING hnsw (embedding vector_cosine_ops)"
    )


def downgrade() -> None:
    op.drop_index('ix_knowledge_chunks_embedding_hnsw', table_name='knowledge_chunks')
    op.drop_index('ix_knowledge_chunks_tenant_document', table_name='knowledge_chunks')
    op.drop_index(op.f('ix_knowledge_chunks_tenant_id'), table_name='knowledge_chunks')
    op.drop_table('knowledge_chunks')

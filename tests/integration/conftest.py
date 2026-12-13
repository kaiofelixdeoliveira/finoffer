"""Integration test fixtures — PostgreSQL real via asyncpg."""

import os
import uuid
from collections.abc import AsyncGenerator

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from finoffer.database import get_db_session
from finoffer.main import app
from finoffer.modules.ai_assistant.rag import models as _rag_models  # noqa: F401
from finoffer.shared.base import Base

TENANT_A_ID = uuid.UUID("aaaaaaaa-0000-0000-0000-000000000001")
TENANT_B_ID = uuid.UUID("bbbbbbbb-0000-0000-0000-000000000002")

_DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql+asyncpg://finoffer:finoffer@localhost:5432/finoffer_test",
)


@pytest_asyncio.fixture(scope="function")
async def pg_engine():
    engine = create_async_engine(_DATABASE_URL, echo=False)
    async with engine.begin() as conn:
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest_asyncio.fixture(scope="function")
async def pg_session(pg_engine) -> AsyncGenerator[AsyncSession, None]:
    factory = async_sessionmaker(pg_engine, expire_on_commit=False)
    async with factory() as session:
        yield session


@pytest_asyncio.fixture(scope="function")
async def _db_override(pg_session: AsyncSession) -> AsyncGenerator[None, None]:
    """Install the DB session override once; both clients share it."""

    async def override_db() -> AsyncGenerator[AsyncSession, None]:
        yield pg_session

    app.dependency_overrides[get_db_session] = override_db
    yield
    app.dependency_overrides.clear()


@pytest_asyncio.fixture(scope="function")
async def client_a(_db_override: None) -> AsyncGenerator[AsyncClient, None]:
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"X-Tenant-Id": str(TENANT_A_ID)},
    ) as c:
        yield c


@pytest_asyncio.fixture(scope="function")
async def client_b(_db_override: None) -> AsyncGenerator[AsyncClient, None]:
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"X-Tenant-Id": str(TENANT_B_ID)},
    ) as c:
        yield c

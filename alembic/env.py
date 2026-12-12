from logging.config import fileConfig

import sqlalchemy as sa
from alembic import context
from sqlalchemy import engine_from_config, pool

from finoffer.config import settings
from finoffer.modules.ai_assistant.rag import models as _rag_models  # noqa: F401
from finoffer.modules.application_workflow import models as _application_models  # noqa: F401
from finoffer.modules.audit import models as _audit_models  # noqa: F401
from finoffer.modules.customer import models as _customer_models  # noqa: F401
from finoffer.modules.offer_management import models as _offer_models  # noqa: F401
from finoffer.modules.product_catalog import models as _product_models  # noqa: F401
from finoffer.shared import outbox as _outbox_models  # noqa: F401
from finoffer.shared.base import Base

# Alembic Config — always uses the sync psycopg2 URL (never asyncpg)
config = context.config
config.set_main_option("sqlalchemy.url", settings.database_url_sync)

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _compare_type(
    context: object,
    inspected_column: object,
    metadata_column: object,
    inspected_type: sa.types.TypeEngine,  # type: ignore[type-arg]
    metadata_type: sa.types.TypeEngine,  # type: ignore[type-arg]
) -> bool | None:
    # UUID columns are stored as VARCHAR(36) by convention (see existing migrations).
    if (
        isinstance(metadata_type, sa.Uuid)
        and isinstance(inspected_type, sa.String)
        and inspected_type.length == 36
    ):
        return False
    return None


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=_compare_type,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=_compare_type,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()

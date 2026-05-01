from logging.config import fileConfig
from alembic import context
from sqlalchemy import engine_from_config, pool

from ph.core.config import settings
from ph.core.models import Base

import ph.core.models
import ph.domain.models


config = context.config
fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _get_database_url() -> str:
    x_args = context.get_x_argument(as_dictionary=True)
    if "dburl" in x_args:
        return x_args["dburl"]
    return settings.database_url


def _to_sync_url(url: str) -> str:
    return url.replace("+asyncpg", "")

def run_migrations_offline() -> None:
    context.configure(
        url=_to_sync_url(_get_database_url()),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()

def run_migrations_online() -> None:
    connectable = engine_from_config(
        {"sqlalchemy.url": _to_sync_url(_get_database_url())},
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()

if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()

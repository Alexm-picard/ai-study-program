import os
from logging.config import fileConfig
from pathlib import Path

from dotenv import load_dotenv

# Load .env from the project root (one level up from alembic/).
# ``override=False`` so an explicit DIRECT_DATABASE_URL wins over .env. With
# override=True, a migration aimed at a local or test database silently ran
# against whatever .env pointed at, production included.
_env_path = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=_env_path, override=False)

from sqlalchemy import engine_from_config, pool

from alembic import context

# Import models for autogenerate support
from models.database import Base
from models.flashcard import Flashcard  # noqa: F401 — ensures table is in metadata

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# Interpret the config file for Python logging.
# This line sets up loggers basically.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# add your model's MetaData object here
# for 'autogenerate' support
# from myapp import mymodel
# target_metadata = mymodel.Base.metadata
target_metadata = Base.metadata

# ---------------------------------------------------------------------------
# Use DIRECT_DATABASE_URL for Alembic migrations.
#
# Why: Supabase exposes two connection endpoints:
#   1. Pooler URL  (PgBouncer, port 6543) — used by the application for
#      efficient connection pooling in serverless / edge environments.
#   2. Direct URL  (port 5432)            — a plain TCP connection to the
#      Postgres primary.
#
# Alembic (and psycopg2) issue SET commands (e.g. SET search_path) during
# migrations.  PgBouncer operates in "transaction" pooling mode by default
# and does not propagate session-level SET commands between transactions,
# which causes migrations to fail or behave unexpectedly.  The direct URL
# bypasses PgBouncer and guarantees a stable session for the full migration
# run.
# ---------------------------------------------------------------------------
direct_db_url = os.environ.get("DIRECT_DATABASE_URL") or os.environ.get("DATABASE_URL")
if not direct_db_url:
    raise RuntimeError(
        "Neither DIRECT_DATABASE_URL nor DATABASE_URL is set. " f"Looked for .env at: {_env_path}"
    )
config.set_main_option("sqlalchemy.url", direct_db_url)

# other values from the config, defined by the needs of env.py,
# can be acquired:
# my_important_option = config.get_main_option("my_important_option")
# ... etc.


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.

    This configures the context with just a URL
    and not an Engine, though an Engine is acceptable
    here as well.  By skipping the Engine creation
    we don't even need a DBAPI to be available.

    Calls to context.execute() here emit the given string to the
    script output.

    """
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode.

    In this scenario we need to create an Engine
    and associate a connection with the context.

    """
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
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

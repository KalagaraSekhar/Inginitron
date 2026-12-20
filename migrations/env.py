from logging.config import fileConfig

from dotenv import load_dotenv
from sqlalchemy import engine_from_config
from sqlalchemy import pool
import app.memory.models
import app.conversations
import app.scalability.jobs
import app.scalability.patch_store
from alembic import context

from app.auth.database import Base
import app.projects.models
from app.auth import models
from app.auth.config import get_database_url


# Load environment variables from .env
load_dotenv(override=False)


# Alembic configuration
config = context.config


# Configure Python logging
if config.config_file_name is not None:
    fileConfig(config.config_file_name)


# Register SQLAlchemy model metadata
target_metadata = Base.metadata


def configure_database_url() -> str:
    """
    Load DATABASE_URL from the environment
    and configure Alembic to use it.
    """
    database_url = get_database_url()

    config.set_main_option(
        "sqlalchemy.url",
        database_url.replace("%", "%%")
    )

    return database_url


def run_migrations_offline() -> None:
    """
    Run migrations without creating an Engine.
    """

    database_url = configure_database_url()

    context.configure(
        url=database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """
    Run migrations using a live database connection.
    """

    configure_database_url()

    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )

        with context.begin_transaction():
            context.run_migrations()

    connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()

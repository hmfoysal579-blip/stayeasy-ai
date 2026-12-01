"""Alembic environment for StayEasy.ai.

All 12 models are imported explicitly so Base.metadata is complete before
autogenerate runs. The database URL comes from the project settings
(settings.database_url), never hardcoded, so DATABASE_URL overrides work
identically in migration and application contexts.
"""
from logging.config import fileConfig
import logging
import re
import sys
from pathlib import Path

from sqlalchemy import engine_from_config, pool
from alembic import context

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# --- All 12 models must be imported before target_metadata is assigned ---
# models/__init__.py only exports 5 of 12; explicit imports are required
# for correct autogenerate. Do NOT replace with `import *`.
from backend.app.database.base import Base                                # noqa: E402
from backend.app.database.models.user import User                          # noqa: F401,E402
from backend.app.database.models.hotel import Hotel                        # noqa: F401,E402
from backend.app.database.models.room import Room                          # noqa: F401,E402
from backend.app.database.models.guest import Guest                        # noqa: F401,E402
from backend.app.database.models.reservation import Reservation            # noqa: F401,E402
from backend.app.database.models.housekeeping_task import HousekeepingTask # noqa: F401,E402
from backend.app.database.models.maintenance_task import MaintenanceTask   # noqa: F401,E402
from backend.app.database.models.complaint import Complaint                # noqa: F401,E402
from backend.app.database.models.menu_item import MenuItem                 # noqa: F401,E402
from backend.app.database.models.notification import Notification          # noqa: F401,E402
from backend.app.database.models.room_service_order import RoomServiceOrder             # noqa: F401,E402
from backend.app.database.models.room_service_order_item import RoomServiceOrderItem    # noqa: F401,E402
from backend.app.database.models.conversation import Conversation           # noqa: F401,E402
from backend.app.database.models.message import Message                      # noqa: F401,E402
from backend.app.database.models.memory_item import MemoryItem               # noqa: F401,E402
from backend.app.database.models.document import Document                  # noqa: F401,E402
from backend.app.database.models.document_extraction import DocumentExtraction  # noqa: F401,E402
from backend.app.database.models.document_embedding import DocumentEmbedding  # noqa: F401,E402

target_metadata = Base.metadata

# Override the DB URL from project settings
from backend.app.config.settings import settings  # noqa: E402
config.set_main_option("sqlalchemy.url", settings.database_url)

def _redact_db_url(url: str) -> str:
    """Remove password from a DB URL for safe logging."""
    if not url:
        return "(unset)"
    return re.sub(r"(://[^:/@]+:)[^@]+(@)", r"\1***\2", url)


logging.getLogger("alembic.env").info(
    "Alembic operating against: %s", _redact_db_url(settings.database_url)
)


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=True,
        compare_type=True,
        compare_server_default=True,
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
            render_as_batch=True,
            compare_type=True,
            compare_server_default=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()

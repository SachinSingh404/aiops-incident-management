"""Alembic uses the same environment-based configuration as the API."""

from alembic import context

from app.core.config import Settings
from app.db.config import Base, create_database_engine
from app.modules.incidents.models import Incident, IncidentEvent  # noqa: F401: register metadata
from app.modules.alerts.models import Alert  # noqa: F401: register metadata
from app.modules.reports.models import IncidentReport  # noqa: F401: register metadata
from app.modules.investigations.models import Investigation  # noqa: F401: register metadata

settings = Settings()
if settings.database_url is None:
    raise RuntimeError("DATABASE_URL is required for migrations")

target_metadata = Base.metadata

if context.is_offline_mode():
    context.configure(
        url=settings.database_url.get_secret_value(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        compare_server_default=True,
    )
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = create_database_engine(settings)
    try:
        with engine.connect() as connection:
            context.configure(
                connection=connection,
                target_metadata=target_metadata,
                compare_type=True,
                compare_server_default=True,
            )
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()

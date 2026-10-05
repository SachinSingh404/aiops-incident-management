"""Shared SQLAlchemy metadata, engine configuration, and session factory."""

from sqlalchemy import MetaData, create_engine
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.core.config import Settings


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention={
        "pk": "pk_%(table_name)s",
        "ck": "ck_%(table_name)s_%(constraint_name)s",
        "ix": "ix_%(column_0_label)s",
        "uq": "uq_%(table_name)s_%(column_0_name)s",
        "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    })


SessionLocal = sessionmaker(autoflush=False, expire_on_commit=False)


def create_database_engine(settings: Settings) -> Engine | None:
    """Build a lazy pool; startup never opens a database connection."""
    if settings.database_url is None:
        return None
    url = make_url(settings.database_url.get_secret_value())
    if url.drivername == "postgresql+psycopg":
        connect_args = {"connect_timeout": 5}
    elif url.drivername == "sqlite":
        connect_args = {"check_same_thread": False}
    else:
        raise ValueError("Use postgresql+psycopg, or sqlite for isolated tests")
    return create_engine(
        url, pool_pre_ping=True,
        **({"pool_timeout": 5} if url.drivername == "postgresql+psycopg" else {}),
        connect_args=connect_args, hide_parameters=True,
    )

"""One session per request, explicit commits, and guaranteed cleanup."""

from collections.abc import Generator

from fastapi import Request
from sqlalchemy.orm import Session

from app.db.config import SessionLocal


def get_db(request: Request) -> Generator[Session, None, None]:
    # An unconfigured engine yields an unbound session: database operations fail
    # without attempting a network connection. Liveness remains independent.
    with SessionLocal(bind=request.app.state.engine) as session:
        try:
            yield session
        except Exception:
            session.rollback()
            raise
        # Closing also rolls back any uncommitted work. Never auto-commit.

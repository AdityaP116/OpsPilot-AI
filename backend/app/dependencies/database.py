"""Database session dependency for FastAPI routes."""

from collections.abc import Generator

from sqlalchemy.orm import Session

from app.database.session import get_session_factory


def get_db() -> Generator[Session, None, None]:
    """Yield a database session and ensure it is closed after the request."""
    session_factory = get_session_factory()
    db = session_factory()
    try:
        yield db
    finally:
        db.close()

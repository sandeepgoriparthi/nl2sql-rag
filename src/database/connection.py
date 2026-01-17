"""Database connection management with connection pooling."""

from contextlib import asynccontextmanager, contextmanager
from typing import AsyncGenerator, Generator, Optional

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import QueuePool, StaticPool

from src.config import get_settings
from src.utils.logging_config import get_logger

logger = get_logger(__name__)


class DatabaseConnection:
    """Manages database connections with pooling support."""

    def __init__(self, database_url: Optional[str] = None, read_only: bool = True):
        """
        Initialize database connection.

        Args:
            database_url: Database connection URL (defaults to config)
            read_only: Enforce read-only mode
        """
        settings = get_settings()
        self.database_url = database_url or settings.database_url
        self.read_only = read_only
        self._engine: Optional[Engine] = None
        self._session_factory: Optional[sessionmaker] = None

    @property
    def engine(self) -> Engine:
        """Get or create the database engine."""
        if self._engine is None:
            self._engine = self._create_engine()
        return self._engine

    def _create_engine(self) -> Engine:
        """Create SQLAlchemy engine with appropriate settings."""
        settings = get_settings()

        # SQLite-specific configuration
        if settings.is_sqlite:
            engine = create_engine(
                self.database_url,
                connect_args={"check_same_thread": False},
                poolclass=StaticPool,
                echo=settings.log_level.upper() == "DEBUG",
            )

            # Enable foreign keys for SQLite
            @event.listens_for(engine, "connect")
            def set_sqlite_pragma(dbapi_connection, connection_record):
                cursor = dbapi_connection.cursor()
                cursor.execute("PRAGMA foreign_keys=ON")
                cursor.close()

        else:
            # PostgreSQL or other databases
            engine = create_engine(
                self.database_url,
                poolclass=QueuePool,
                pool_size=5,
                max_overflow=10,
                pool_timeout=30,
                pool_recycle=1800,
                echo=settings.log_level.upper() == "DEBUG",
            )

        logger.info(
            "database_engine_created",
            database_url=self._mask_url(self.database_url),
            read_only=self.read_only,
        )

        return engine

    def _mask_url(self, url: str) -> str:
        """Mask sensitive parts of database URL for logging."""
        if "@" in url:
            # Mask password in URL
            parts = url.split("@")
            prefix = parts[0].rsplit(":", 1)[0]
            return f"{prefix}:***@{parts[1]}"
        return url

    @property
    def session_factory(self) -> sessionmaker:
        """Get session factory."""
        if self._session_factory is None:
            self._session_factory = sessionmaker(
                bind=self.engine,
                autocommit=False,
                autoflush=False,
            )
        return self._session_factory

    @contextmanager
    def get_session(self) -> Generator[Session, None, None]:
        """
        Get a database session context manager.

        Yields:
            SQLAlchemy Session
        """
        session = self.session_factory()
        try:
            yield session
            if not self.read_only:
                session.commit()
        except Exception as e:
            session.rollback()
            logger.error("database_session_error", error=str(e))
            raise
        finally:
            session.close()

    def execute_query(self, query: str, params: Optional[dict] = None) -> list:
        """
        Execute a raw SQL query.

        Args:
            query: SQL query string
            params: Query parameters

        Returns:
            List of result rows
        """
        with self.get_session() as session:
            result = session.execute(text(query), params or {})
            return result.fetchall()

    def get_tables(self) -> list[str]:
        """Get list of all tables in the database."""
        from sqlalchemy import inspect

        inspector = inspect(self.engine)
        return inspector.get_table_names()

    def test_connection(self) -> bool:
        """Test database connection."""
        try:
            with self.get_session() as session:
                session.execute(text("SELECT 1"))
            logger.info("database_connection_test", status="success")
            return True
        except Exception as e:
            logger.error("database_connection_test", status="failed", error=str(e))
            return False

    def close(self) -> None:
        """Close database connection and dispose engine."""
        if self._engine is not None:
            self._engine.dispose()
            self._engine = None
            self._session_factory = None
            logger.info("database_connection_closed")


# Global connection instance
_db_connection: Optional[DatabaseConnection] = None


def get_db_connection(
    database_url: Optional[str] = None,
    read_only: bool = True,
) -> DatabaseConnection:
    """
    Get or create the global database connection.

    Args:
        database_url: Optional database URL override
        read_only: Enforce read-only mode

    Returns:
        DatabaseConnection instance
    """
    global _db_connection

    if _db_connection is None:
        _db_connection = DatabaseConnection(database_url, read_only)

    return _db_connection


def reset_db_connection() -> None:
    """Reset the global database connection."""
    global _db_connection
    if _db_connection is not None:
        _db_connection.close()
        _db_connection = None

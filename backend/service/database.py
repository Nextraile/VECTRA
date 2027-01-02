"""Shared PostgreSQL connection pool and schema bootstrap.

PostgreSQL stores admin accounts, question logs, and aggregate answer stats.
The Chroma collection remains the source of truth for Q&A knowledge entries.
"""

from contextlib import contextmanager
from threading import Lock

from psycopg2.pool import ThreadedConnectionPool

from common.config import BACKEND_DIR, settings


class Database:
    """Lazy thread-safe PostgreSQL connection pool."""

    def __init__(self):
        self._pool: ThreadedConnectionPool | None = None
        self._lock = Lock()
        self._schema_ready = False

    def _get_pool(self) -> ThreadedConnectionPool:
        if self._pool is None:
            with self._lock:
                if self._pool is None:
                    self._pool = ThreadedConnectionPool(
                        minconn=1,
                        maxconn=10,
                        dbname=settings.DATABASE_NAME,
                        user=settings.DATABASE_USER,
                        password=settings.DATABASE_PASSWORD,
                        host=settings.DATABASE_HOST,
                        port=settings.DATABASE_PORT,
                    )
        return self._pool

    def _ensure_schema(self, conn) -> None:
        if self._schema_ready:
            return
        with self._lock:
            if self._schema_ready:
                return
            schema_path = BACKEND_DIR / "db" / "init.sql"
            with conn.cursor() as cur:
                cur.execute(schema_path.read_text(encoding="utf-8"))
            conn.commit()
            self._schema_ready = True

    @contextmanager
    def connection(self):
        """Yield a pooled connection, committing on success and rolling back on error."""
        pool = self._get_pool()
        conn = pool.getconn()
        try:
            self._ensure_schema(conn)
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            pool.putconn(conn)

    def close(self) -> None:
        """Close all pooled connections (safe to call repeatedly)."""
        if self._pool is not None:
            with self._lock:
                if self._pool is not None:
                    self._pool.closeall()
                    self._pool = None
                    self._schema_ready = False


database = Database()

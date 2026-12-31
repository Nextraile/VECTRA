"""
PostgreSQL-backed storage for admin authentication only.

Q&A content and retrieval metadata continue to live in ChromaDB.
The connection is opened lazily so application startup and the existing test
suite do not require a running PostgreSQL instance.
"""

import psycopg2
from psycopg2.extras import RealDictCursor

from common.config import settings


class UsersService:
    def __init__(self):
        self.conn = None

    def _get_conn(self):
        if self.conn is None:
            self.conn = psycopg2.connect(
                dbname=settings.DATABASE_NAME,
                user=settings.DATABASE_USER,
                password=settings.DATABASE_PASSWORD,
                host=settings.DATABASE_HOST,
                port=settings.DATABASE_PORT,
            )
        return self.conn

    def close(self) -> None:
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    def get_by_username(self, username: str) -> dict | None:
        with self._get_conn().cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                "SELECT id, username, email, password_hash, role FROM users "
                "WHERE username = %s",
                (username,),
            )
            row = cur.fetchone()
            return dict(row) if row is not None else None

    def get_by_email(self, email: str) -> dict | None:
        with self._get_conn().cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                "SELECT id, username, email, password_hash, role FROM users "
                "WHERE email = %s",
                (email,),
            )
            row = cur.fetchone()
            return dict(row) if row is not None else None

    def list_users(self) -> list[dict]:
        with self._get_conn().cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                "SELECT id, username, email, role, created_at FROM users "
                "ORDER BY id"
            )
            return [dict(row) for row in cur.fetchall()]

    def create_admin(
        self,
        username: str,
        email: str,
        password_hash: str,
        role: str = "admin",
    ) -> dict:
        conn = self._get_conn()
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                "INSERT INTO users (username, email, password_hash, role) "
                "VALUES (%s, %s, %s, %s) "
                "RETURNING id, username, email, role, created_at",
                (username, email, password_hash, role),
            )
            row = dict(cur.fetchone())
        conn.commit()
        return row

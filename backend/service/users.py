"""PostgreSQL-backed storage for administrator accounts."""

from psycopg2.extras import RealDictCursor

from service.database import database as default_database


class UsersService:
    """Manage admin/superadmin accounts using the shared connection pool."""

    def __init__(self, database=None):
        self.database = database or default_database

    def close(self) -> None:
        self.database.close()

    def get_by_username(self, username: str) -> dict | None:
        with (
            self.database.connection() as conn,
            conn.cursor(cursor_factory=RealDictCursor) as cur,
        ):
            cur.execute(
                "SELECT id, username, email, password_hash, role FROM users "
                "WHERE username = %s",
                (username,),
            )
            row = cur.fetchone()
            return dict(row) if row is not None else None

    def get_by_email(self, email: str) -> dict | None:
        with (
            self.database.connection() as conn,
            conn.cursor(cursor_factory=RealDictCursor) as cur,
        ):
            cur.execute(
                "SELECT id, username, email, password_hash, role FROM users "
                "WHERE email = %s",
                (email,),
            )
            row = cur.fetchone()
            return dict(row) if row is not None else None

    def get_by_id(self, user_id: int) -> dict | None:
        with (
            self.database.connection() as conn,
            conn.cursor(cursor_factory=RealDictCursor) as cur,
        ):
            cur.execute(
                "SELECT id, username, email, role FROM users WHERE id = %s",
                (user_id,),
            )
            row = cur.fetchone()
            return dict(row) if row is not None else None

    def list_users(self) -> list[dict]:
        with (
            self.database.connection() as conn,
            conn.cursor(cursor_factory=RealDictCursor) as cur,
        ):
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
    ) -> dict | None:
        """Insert an admin; return None when username/email already exists."""
        with (
            self.database.connection() as conn,
            conn.cursor(cursor_factory=RealDictCursor) as cur,
        ):
            cur.execute(
                "INSERT INTO users (username, email, password_hash, role) "
                "VALUES (%s, %s, %s, %s) "
                "ON CONFLICT DO NOTHING "
                "RETURNING id, username, email, role, created_at",
                (username, email, password_hash, role),
            )
            row = cur.fetchone()
            return dict(row) if row is not None else None

    def delete_admin(self, user_id: int) -> dict | None:
        """Delete an admin account; superadmin accounts are never deleted."""
        with (
            self.database.connection() as conn,
            conn.cursor(cursor_factory=RealDictCursor) as cur,
        ):
            cur.execute(
                "DELETE FROM users WHERE id = %s AND role = 'admin' "
                "RETURNING id, username, email, role",
                (user_id,),
            )
            row = cur.fetchone()
            return dict(row) if row is not None else None

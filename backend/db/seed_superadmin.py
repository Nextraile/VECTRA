"""
Create the initial superadmin account from SUPERADMIN_* environment variables.

Run once after the database is initialized:

    python db/seed_superadmin.py

The password is hashed with bcrypt; nothing is hardcoded in the SQL schema.
"""

import os
import sys
from pathlib import Path

import bcrypt
import psycopg2

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from common.config import settings


def main() -> None:
    username = os.getenv("SUPERADMIN_USERNAME", "superadmin")
    email = os.getenv("SUPERADMIN_EMAIL", "")
    password = os.getenv("SUPERADMIN_PASSWORD", "")

    if not email or not password:
        raise SystemExit(
            "SUPERADMIN_EMAIL and SUPERADMIN_PASSWORD must be set in backend/.env"
        )

    password_hash = bcrypt.hashpw(
        password.encode("utf-8"), bcrypt.gensalt()
    ).decode("utf-8")

    conn = psycopg2.connect(
        dbname=settings.DATABASE_NAME,
        user=settings.DATABASE_USER,
        password=settings.DATABASE_PASSWORD,
        host=settings.DATABASE_HOST,
        port=settings.DATABASE_PORT,
    )
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO users (username, email, password_hash, role)
                VALUES (%s, %s, %s, 'superadmin')
                ON CONFLICT (username) DO NOTHING
                """,
                (username, email, password_hash),
            )
        conn.commit()
        print(f"Superadmin '{username}' is ready.")
    finally:
        conn.close()


if __name__ == "__main__":
    main()

"""PostgreSQL-backed question logging and aggregate answer statistics."""

from psycopg2.extras import RealDictCursor

from service.database import database as default_database


class AnalyticsService:
    """Record every /api/answer call and expose admin analytics queries."""

    def __init__(self, database=None):
        self.database = database or default_database

    def log_answer(self, question: str, confidence: str) -> None:
        """Deduplicate the question row and atomically bump the counters.

        Every call increments the aggregate stats (including cached hits and
        repeated questions), while ``question_logs`` keeps only the first
        occurrence of each exact question string.
        """
        if confidence not in ("confident", "unsure"):
            raise ValueError("confidence harus 'confident' atau 'unsure'.")

        confident_inc = 1 if confidence == "confident" else 0
        unsure_inc = 1 if confidence == "unsure" else 0

        with self.database.connection() as conn, conn.cursor() as cur:
            cur.execute(
                """
                WITH inserted AS (
                    INSERT INTO question_logs (question, confidence)
                    VALUES (%s, %s)
                    ON CONFLICT (question) DO NOTHING
                )
                INSERT INTO answer_stats (
                    id,
                    confident_count,
                    unsure_count,
                    total_count,
                    updated_at
                )
                VALUES (1, %s, %s, 1, CURRENT_TIMESTAMP)
                ON CONFLICT (id) DO UPDATE SET
                    confident_count = answer_stats.confident_count
                        + EXCLUDED.confident_count,
                    unsure_count = answer_stats.unsure_count
                        + EXCLUDED.unsure_count,
                    total_count = answer_stats.total_count
                        + EXCLUDED.total_count,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (
                    question,
                    confidence,
                    confident_inc,
                    unsure_inc,
                ),
            )

    def list_questions(
        self,
        confidence: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[dict], int]:
        """Return paginated question logs, optionally filtered by confidence."""
        if confidence is not None and confidence not in ("confident", "unsure"):
            raise ValueError("confidence harus 'confident' atau 'unsure'.")
        if page < 1:
            raise ValueError("page harus lebih besar dari nol.")
        if not 1 <= page_size <= 100:
            raise ValueError("page_size harus antara 1 dan 100.")

        where = ""
        params: list = []
        if confidence is not None:
            where = "WHERE confidence = %s"
            params.append(confidence)

        with (
            self.database.connection() as conn,
            conn.cursor(cursor_factory=RealDictCursor) as cur,
        ):
            cur.execute(
                f"SELECT COUNT(*) AS total FROM question_logs {where}",
                params,
            )
            total = int(cur.fetchone()["total"])

            cur.execute(
                f"""
                SELECT id, question, confidence, created_at
                FROM question_logs
                {where}
                ORDER BY created_at DESC, id DESC
                LIMIT %s OFFSET %s
                """,
                [*params, page_size, (page - 1) * page_size],
            )
            items = [dict(row) for row in cur.fetchall()]

        return items, total

    def get_stats(self) -> dict:
        """Return the single-row aggregate counters."""
        with (
            self.database.connection() as conn,
            conn.cursor(cursor_factory=RealDictCursor) as cur,
        ):
            cur.execute(
                """
                SELECT confident_count, unsure_count, total_count, updated_at
                FROM answer_stats
                WHERE id = 1
                """
            )
            row = cur.fetchone()

        if row is None:
            return {
                "confident_count": 0,
                "unsure_count": 0,
                "total_count": 0,
                "updated_at": None,
            }

        return dict(row)

    def close(self) -> None:
        """Release the shared pool; safe to call repeatedly."""
        self.database.close()

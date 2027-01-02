"""Append-only audit log for admin and superadmin actions.

One JSON object per line in a single file (configured by
``ADMIN_AUDIT_LOG_PATH``). File writes are best-effort: an audit failure must
never break an API response.
"""

import json
import logging
from datetime import UTC, datetime
from threading import Lock

from common.config import settings

logger = logging.getLogger(__name__)
_lock = Lock()


def write_admin_audit(
    *,
    action: str,
    status: int,
    actor: str | None = None,
    role: str | None = None,
    ip: str | None = None,
    detail: str | None = None,
) -> None:
    """Append one audit event to the configured log file."""
    event = {
        "timestamp": datetime.now(UTC).isoformat(),
        "actor": actor or "anonymous",
        "role": role,
        "action": action,
        "status": status,
        "ip": ip,
        "detail": detail,
    }
    path = settings.ADMIN_AUDIT_LOG_PATH
    try:
        line = json.dumps(event, ensure_ascii=False)
        with _lock:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as handle:
                handle.write(line + "\n")
    except Exception:
        logger.exception("Failed to write admin audit log")


def read_admin_audit_logs(
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[dict], int]:
    """Read newest-first paginated admin audit events from the log file."""
    if page < 1:
        raise ValueError("page harus lebih besar dari nol.")
    if not 1 <= page_size <= 100:
        raise ValueError("page_size harus antara 1 dan 100.")

    path = settings.ADMIN_AUDIT_LOG_PATH
    if not path.is_file():
        return [], 0

    events: list[dict] = []
    with _lock:
        lines = path.read_text(encoding="utf-8").splitlines()
    for line in lines:
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(event, dict):
            events.append(event)

    events.reverse()
    total = len(events)
    start = (page - 1) * page_size
    return events[start : start + page_size], total

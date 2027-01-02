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

"""Tests for admin Q&A CRUD, question logging, stats, roles, and audit."""

import json
from contextlib import contextmanager
from datetime import UTC, datetime
from unittest.mock import MagicMock, patch

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from common.config import settings
from service.analytics import AnalyticsService
from service.audit import write_admin_audit
from service.auth import create_access_token, require_admin
from service.cache import AnswerCache
from service.llm import AssistantResponse
from service.routes import router


def _make_app(retriever=None, analytics=None, users=None, cache=None):
    app = FastAPI()
    app.include_router(router)
    app.state.retriever_service = retriever or MagicMock()
    app.state.analytics_service = analytics or MagicMock()
    app.state.users_service = users or MagicMock()
    app.state.answer_cache = cache
    return app


def _auth(role="admin", username="admin1", user_id=2):
    token = create_access_token(user_id, role, username)
    return {"Authorization": f"Bearer {token}"}


def test_require_admin_allows_admin_and_superadmin():
    assert require_admin({"sub": "1", "role": "admin"})["role"] == "admin"
    assert require_admin({"sub": "1", "role": "superadmin"})["role"] == "superadmin"
    try:
        require_admin({"sub": "1", "role": "viewer"})
    except HTTPException as exc:
        assert exc.status_code == 403
    else:
        raise AssertionError("invalid role should be rejected")


def test_admin_qa_crud_and_cache_clear():
    row = {
        "id": "11111111-1111-4111-8111-111111111111",
        "document": "Di mana ruang podcast?",
        "metadata": {
            "question": "Di mana ruang podcast?",
            "answers": "Lantai 1.",
            "source": "qa.csv",
        },
    }
    retriever = MagicMock()
    retriever.list_documents.return_value = ([row], 1)
    retriever.get_document.return_value = row
    retriever.find_by_question.return_value = []
    retriever.delete_document.return_value = True
    cache = MagicMock()
    app = _make_app(retriever=retriever, cache=cache)
    client = TestClient(app)
    headers = _auth()

    listed = client.get("/api/admin/qa?page=1&page_size=10", headers=headers)
    assert listed.status_code == 200
    assert listed.json()["total"] == 1
    assert listed.json()["items"][0]["answers"] == "Lantai 1."

    created = client.post(
        "/api/admin/qa",
        headers=headers,
        json={
            "question": "Di mana ruang rapat?",
            "answers": "Lantai 1.",
            "image": "https://example.org/rapat.jpg",
            "link": ["https://example.org/rapat"],
        },
    )
    assert created.status_code == 201
    body = created.json()
    assert body["question"] == "Di mana ruang rapat?"
    assert body["link"] == ["https://example.org/rapat"]
    assert body["source"] == "admin"
    assert body["created_at"]
    assert body["updated_at"] == body["created_at"]
    retriever.upsert_document.assert_called_once()
    cache.clear.assert_called_once()

    retriever.find_by_question.return_value = [row]
    duplicate = client.post(
        "/api/admin/qa",
        headers=headers,
        json={"question": "Di mana ruang podcast?", "answers": "Lantai 1."},
    )
    assert duplicate.status_code == 409

    retriever.find_by_question.return_value = [row]
    updated = client.put(
        f"/api/admin/qa/{row['id']}",
        headers=headers,
        json={
            "question": "Di mana ruang podcast?",
            "answers": "Lantai 1, dekat lobi.",
            "link": ["https://example.org/podcast"],
        },
    )
    assert updated.status_code == 200
    assert updated.json()["answers"] == "Lantai 1, dekat lobi."
    retriever.update_document.assert_called_once()

    retriever.get_document.return_value = None
    missing = client.put(
        "/api/admin/qa/does-not-exist",
        headers=headers,
        json={"question": "Q?", "answers": "A."},
    )
    assert missing.status_code == 404

    deleted = client.delete(f"/api/admin/qa/{row['id']}", headers=headers)
    assert deleted.status_code == 200
    assert deleted.json() == {"deleted": True, "id": row["id"]}
    retriever.delete_document.return_value = False
    missing_delete = client.delete("/api/admin/qa/missing", headers=headers)
    assert missing_delete.status_code == 404

    unauthenticated = client.get("/api/admin/qa")
    assert unauthenticated.status_code == 401


def test_admin_questions_and_stats():
    analytics = MagicMock()
    analytics.list_questions.return_value = (
        [
            {
                "id": 1,
                "question": "Di mana ruang podcast?",
                "confidence": "unsure",
                "created_at": datetime.now(UTC),
            }
        ],
        1,
    )
    analytics.get_stats.return_value = {
        "confident_count": 3,
        "unsure_count": 1,
        "total_count": 4,
        "updated_at": datetime.now(UTC),
    }
    app = _make_app(analytics=analytics)
    client = TestClient(app)
    headers = _auth(role="admin")

    listed = client.get(
        "/api/admin/questions?confidence=unsure&page=1&page_size=10",
        headers=headers,
    )
    assert listed.status_code == 200
    assert listed.json()["total"] == 1
    assert listed.json()["items"][0]["confidence"] == "unsure"
    analytics.list_questions.assert_called_once_with("unsure", 1, 10)

    stats = client.get("/api/admin/stats", headers=headers)
    assert stats.status_code == 200
    assert stats.json()["confident_count"] == 3
    assert stats.json()["total_count"] == 4


def test_admin_qa_search_and_sort():
    retriever = MagicMock()
    retriever.list_documents.return_value = ([], 0)
    app = _make_app(retriever=retriever)
    client = TestClient(app)

    response = client.get(
        "/api/admin/qa?page=2&page_size=10&search=podcast&sort_by=answers&sort_order=desc",
        headers=_auth(),
    )
    assert response.status_code == 200
    retriever.list_documents.assert_called_once_with(
        10,
        10,
        "podcast",
        "answers",
        "desc",
    )


def test_admin_activity_logs_are_paginated_newest_first():
    path = settings.ADMIN_AUDIT_LOG_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "timestamp": "2027-01-02T00:00:00+00:00",
                        "actor": "admin1",
                        "role": "admin",
                        "action": "GET /api/admin/qa",
                        "status": 200,
                        "ip": "127.0.0.1",
                        "detail": None,
                    }
                ),
                json.dumps(
                    {
                        "timestamp": "2027-01-02T00:00:01+00:00",
                        "actor": "superadmin",
                        "role": "superadmin",
                        "action": "POST /api/login",
                        "status": 200,
                        "ip": "127.0.0.1",
                        "detail": "login success",
                    }
                ),
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    app = _make_app()
    client = TestClient(app)
    response = client.get("/api/admin/activity?page=1&page_size=10", headers=_auth())
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 2
    assert body["items"][0]["action"] == "POST /api/login"
    assert body["items"][1]["action"] == "GET /api/admin/qa"

    page2 = client.get("/api/admin/activity?page=2&page_size=1", headers=_auth())
    assert page2.status_code == 200
    assert page2.json()["total"] == 2
    assert page2.json()["items"][0]["action"] == "GET /api/admin/qa"


def test_public_stats_requires_no_auth():
    analytics = MagicMock()
    analytics.get_stats.return_value = {
        "confident_count": 5,
        "unsure_count": 2,
        "total_count": 7,
        "updated_at": datetime.now(UTC),
    }
    app = _make_app(analytics=analytics)
    client = TestClient(app)

    response = client.get("/api/public/stats")
    assert response.status_code == 200
    assert response.json()["total_count"] == 7


def test_admin_delete_user_is_superadmin_only_and_protects_superadmin():
    users = MagicMock()
    users.get_by_id.return_value = {
        "id": 2,
        "username": "admin2",
        "email": "admin2@undip.ac.id",
        "role": "admin",
    }
    users.delete_admin.return_value = {"id": 2, "role": "admin"}
    app = _make_app(users=users)
    client = TestClient(app)

    denied = client.delete("/api/admin/users/2", headers=_auth(role="admin"))
    assert denied.status_code == 403

    deleted = client.delete("/api/admin/users/2", headers=_auth(role="superadmin"))
    assert deleted.status_code == 200
    assert deleted.json() == {"deleted": True, "id": 2}

    users.get_by_id.return_value = {
        "id": 1,
        "username": "superadmin",
        "email": "superadmin@undip.ac.id",
        "role": "superadmin",
    }
    protected = client.delete(
        "/api/admin/users/1",
        headers=_auth(role="superadmin"),
    )
    assert protected.status_code == 403

    users.get_by_id.return_value = None
    missing = client.delete("/api/admin/users/99", headers=_auth(role="superadmin"))
    assert missing.status_code == 404


def _answer_client():
    retriever = MagicMock()
    retriever.search.return_value = [
        {
            "document": "Di mana ruang podcast?",
            "metadata": {"answer": "Lantai 1."},
            "distance": 0.2,
        }
    ]
    llm = MagicMock()
    llm.generate_answer.return_value = AssistantResponse(
        confidence="confident",
        text_answer="Lantai 1.",
        text_tts="Lantai satu.",
    )
    tts = MagicMock()
    tts.synthesize.return_value = (b"fake-wav", 1.0)
    analytics = MagicMock()
    cache = AnswerCache(maxsize=8, ttl_seconds=60)
    app = _make_app(
        retriever=retriever,
        analytics=analytics,
        cache=cache,
    )
    app.state.llm_service = llm
    app.state.tts_service = tts
    return app, analytics


def test_answer_logs_every_call_including_cache_hits():
    app, analytics = _answer_client()
    client = TestClient(app)

    first = client.post("/api/answer", json={"question": "Di mana ruang podcast?"})
    second = client.post("/api/answer", json={"question": "Di mana ruang podcast?"})

    assert first.status_code == 200
    assert second.status_code == 200
    assert second.json()["cached"] is True
    assert analytics.log_answer.call_count == 2
    assert analytics.log_answer.call_args_list[0].args == (
        "Di mana ruang podcast?",
        "confident",
    )


def test_answer_logs_unsure_without_documents():
    app, analytics = _answer_client()
    app.state.retriever_service.search.return_value = []
    client = TestClient(app)

    response = client.post("/api/answer", json={"question": "Tidak ada di KB"})
    assert response.status_code == 200
    assert response.json()["confidence"] == "unsure"
    analytics.log_answer.assert_called_once_with("Tidak ada di KB", "unsure")


def test_analytics_service_log_answer_and_queries():
    class FakeCursor:
        def __init__(self):
            self.executed = []
            self._fetchall = []
            self._fetchone = None

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, sql, params=None):
            self.executed.append((sql, params))
            if "SELECT COUNT(*) AS total" in sql:
                self._fetchone = {"total": 2}
            elif "SELECT id, question, confidence, created_at" in sql:
                self._fetchall = [
                    {
                        "id": 1,
                        "question": "Q?",
                        "confidence": "unsure",
                        "created_at": datetime.now(UTC),
                    }
                ]
            elif "SELECT confident_count" in sql:
                self._fetchone = {
                    "confident_count": 2,
                    "unsure_count": 1,
                    "total_count": 3,
                    "updated_at": datetime.now(UTC),
                }

        def fetchone(self):
            return self._fetchone

        def fetchall(self):
            return self._fetchall

    class FakeConn:
        def __init__(self):
            self.cursor_obj = FakeCursor()

        def cursor(self, *args, **kwargs):
            return self.cursor_obj

    class FakeDatabase:
        def __init__(self):
            self.conn = FakeConn()

        @contextmanager
        def connection(self):
            yield self.conn

    fake_db = FakeDatabase()
    service = AnalyticsService(database=fake_db)

    service.log_answer("Q?", "confident")
    sql, params = fake_db.conn.cursor_obj.executed[0]
    assert "ON CONFLICT (question) DO NOTHING" in sql
    assert params == ("Q?", "confident", 1, 0)

    items, total = service.list_questions(confidence="unsure", page=2, page_size=1)
    assert total == 2
    assert items[0]["confidence"] == "unsure"
    stats = service.get_stats()
    assert stats["total_count"] == 3


def test_admin_image_upload_and_serve():
    app = _make_app()
    client = TestClient(app)
    headers = _auth()

    upload = client.post(
        "/api/admin/qa/image",
        headers=headers,
        files={"file": ("photo.png", b"\x89PNG\r\n\x1a\nfake-image", "image/png")},
    )
    assert upload.status_code == 201
    url = upload.json()["url"]
    assert url.startswith("/api/images/")
    assert url.endswith(".png")
    filename = url.rsplit("/", 1)[1]
    assert (settings.IMAGE_UPLOAD_DIR / filename).is_file()

    served = client.get(url)
    assert served.status_code == 200
    assert served.content.startswith(b"\x89PNG")

    denied = client.post(
        "/api/admin/qa/image",
        files={"file": ("photo.png", b"data", "image/png")},
    )
    assert denied.status_code == 401

    wrong_type = client.post(
        "/api/admin/qa/image",
        headers=headers,
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert wrong_type.status_code == 415

    traversal = client.get("/api/images/..%2Fsecret.png")
    assert traversal.status_code == 404


def test_audit_log_writes_one_json_line():
    path = settings.ADMIN_AUDIT_LOG_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    before = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    write_admin_audit(
        action="TEST /api/admin/qa",
        status=200,
        actor="admin1",
        role="admin",
        ip="127.0.0.1",
        detail="page=1",
    )
    after = path.read_text(encoding="utf-8").splitlines()
    assert len(after) == len(before) + 1
    event = json.loads(after[-1])
    assert event["action"] == "TEST /api/admin/qa"
    assert event["actor"] == "admin1"
    assert event["role"] == "admin"
    assert event["status"] == 200


@contextmanager
def _patched_main(fake_retriever):
    with (
        patch("service.main.stt_service"),
        patch("service.main.tts_service"),
        patch("service.main.RetrieverService", return_value=fake_retriever),
        patch("service.main.LLMService"),
    ):
        yield


def test_admin_middleware_protects_and_logs_admin_requests():
    from service.main import app as main_app

    fake_retriever = MagicMock()
    fake_retriever.list_documents.return_value = ([], 0)
    with _patched_main(fake_retriever), TestClient(main_app) as client:
        denied = client.get("/api/admin/qa")
        assert denied.status_code == 401

        allowed = client.get("/api/admin/qa", headers=_auth())
        assert allowed.status_code == 200

    path = settings.ADMIN_AUDIT_LOG_PATH
    events = [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
    ]
    assert any(
        event["action"] == "GET /api/admin/qa" and event["status"] == 401
        for event in events
    )
    assert any(
        event["action"] == "GET /api/admin/qa"
        and event["status"] == 200
        and event["actor"] == "admin1"
        for event in events
    )

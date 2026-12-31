"""
Tests for JWT helpers and admin authentication endpoints.
"""

from datetime import UTC, datetime
from unittest.mock import MagicMock, patch

import jwt
import pytest
from fastapi import HTTPException

from common.config import settings
from service.auth import (
    create_access_token,
    decode_access_token,
    hash_password,
    require_superadmin,
    verify_password,
)
from service.routes import router


def test_password_hash_roundtrip():
    password_hash = hash_password("secret-password")
    assert password_hash != "secret-password"
    assert verify_password("secret-password", password_hash)
    assert not verify_password("wrong-password", password_hash)


def test_create_access_token_is_timezone_aware_and_decodes():
    token = create_access_token(7, "superadmin")
    payload = jwt.decode(token, settings.JWT_SECRET, algorithms=["HS256"])
    assert payload["sub"] == "7"
    assert payload["role"] == "superadmin"
    assert payload["exp"] > payload["iat"]
    assert abs(datetime.now(UTC).timestamp() - payload["iat"]) < 5
    assert decode_access_token(token) == payload


def test_decode_expired_token_rejected():
    token = create_access_token(7, "admin")
    with (
        patch("service.auth.jwt.decode", side_effect=jwt.ExpiredSignatureError),
        pytest.raises(HTTPException) as exc,
    ):
        decode_access_token(token)
    assert exc.value.status_code == 401


def test_require_superadmin_rejects_admin():
    with pytest.raises(HTTPException) as exc:
        require_superadmin({"sub": "1", "role": "admin"})
    assert exc.value.status_code == 403


def test_login_success_and_failure():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    app = FastAPI()
    app.include_router(router)

    users = MagicMock()
    hashes = {
        "superadmin": hash_password("secret-password"),
        "nonexistent": hash_password("irrelevant"),
    }
    users.get_by_username.side_effect = lambda name: {
        "id": 1,
        "username": name,
        "email": f"{name}@undip.ac.id",
        "password_hash": hashes[name],
        "role": "superadmin",
    } if name in hashes else None
    app.state.users_service = users

    client = TestClient(app)
    ok = client.post(
        "/api/login",
        json={"username": "superadmin", "password": "secret-password"},
    )
    assert ok.status_code == 200
    body = ok.json()
    assert body["role"] == "superadmin"
    assert body["user_id"] == 1
    assert decode_access_token(body["access_token"])["sub"] == "1"

    bad = client.post(
        "/api/login",
        json={"username": "superadmin", "password": "wrong"},
    )
    assert bad.status_code == 401

    missing = client.post("/api/login", json={"username": "superadmin"})
    assert missing.status_code == 422


def test_create_admin_requires_superadmin_token():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    app = FastAPI()
    app.include_router(router)
    users = MagicMock()
    users.get_by_username.return_value = None
    users.get_by_email.return_value = None
    users.create_admin.return_value = {
        "id": 2,
        "username": "admin2",
        "email": "admin2@undip.ac.id",
        "role": "admin",
    }
    app.state.users_service = users

    client = TestClient(app)
    admin_token = create_access_token(1, "admin")
    denied = client.post(
        "/api/admin/users",
        json={
            "username": "admin2",
            "email": "admin2@undip.ac.id",
            "password": "password123",
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert denied.status_code == 403

    super_token = create_access_token(1, "superadmin")
    created = client.post(
        "/api/admin/users",
        json={
            "username": "admin2",
            "email": "admin2@undip.ac.id",
            "password": "password123",
        },
        headers={"Authorization": f"Bearer {super_token}"},
    )
    assert created.status_code == 201
    assert created.json()["username"] == "admin2"

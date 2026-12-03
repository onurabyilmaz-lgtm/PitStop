import json
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from app import auth
from app.auth import User, create_token, hash_password, require_roles, verify_password
from app.config import get_settings
from app.errors import install_handlers


def test_hash_roundtrip():
    stored = hash_password("s3cret")
    assert stored.startswith("pbkdf2_sha256$600000$")
    assert verify_password("s3cret", stored)


def test_wrong_password_rejected():
    assert not verify_password("nope", hash_password("s3cret"))


@pytest.fixture
def accounts(tmp_path, monkeypatch):
    path = tmp_path / "accounts.json"
    path.write_text(json.dumps([
        {"username": "kemal", "display_name": "Kemal Sarıgül", "role": "technician",
         "technician_id": 1, "password_hash": hash_password("pw-kemal")},
    ]), encoding="utf-8")
    monkeypatch.setattr(auth, "accounts_file", lambda: path)
    return path


def test_login_ok_returns_token_and_role(client, accounts):
    r = client.post("/auth/login", json={"username": "kemal", "password": "pw-kemal"})
    assert r.status_code == 200
    body = r.json()
    assert body["user"] == {"username": "kemal", "display_name": "Kemal Sarıgül",
                            "role": "technician", "technician_id": 1}
    me = client.get("/auth/me", headers={"Authorization": f"Bearer {body['token']}"})
    assert me.json()["username"] == "kemal"


def test_login_bad_password_401(client, accounts):
    bad = client.post("/auth/login", json={"username": "kemal", "password": "x"})
    unknown = client.post("/auth/login", json={"username": "ghost", "password": "x"})
    assert bad.status_code == unknown.status_code == 401
    assert bad.json()["message"] == unknown.json()["message"]


def test_missing_token_401(client):
    r = client.get("/auth/me")
    assert r.status_code == 401
    assert r.json()["code"] == "AUTH"


def test_expired_token_401(client):
    token = jwt.encode({"sub": "x", "role": "manager", "name": "X", "tid": None,
                        "exp": datetime.now(timezone.utc) - timedelta(minutes=1)},
                       get_settings().jwt_secret, algorithm="HS256")
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_forged_token_401(client):
    token = jwt.encode({"sub": "x", "role": "manager", "name": "X", "tid": None,
                        "exp": datetime.now(timezone.utc) + timedelta(hours=1)},
                       "another-secret-that-is-long-enough-123", algorithm="HS256")
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


@pytest.fixture
def guarded():
    app = FastAPI()
    install_handlers(app)

    @app.get("/only-advisor")
    def only_advisor(user: User = Depends(require_roles("advisor"))):
        return {"role": user.role}
    return TestClient(app)


def test_role_forbidden_403(guarded, headers):
    r = guarded.get("/only-advisor", headers=headers("warehouse"))
    assert r.status_code == 403
    assert r.json()["code"] == "FORBIDDEN"


def test_manager_passes_any_role(guarded, headers):
    assert guarded.get("/only-advisor", headers=headers("manager")).status_code == 200
    assert guarded.get("/only-advisor", headers=headers("advisor")).status_code == 200

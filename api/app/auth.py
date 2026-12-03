"""Application-level login and roles (there is no Users table, report 1.5).

Accounts live in api/accounts.json (git-ignored) with PBKDF2 password hashes.
A signed token (HS256, 8 hours) carries the role and, for technicians, the
technician_id that defines "my orders".
"""
import base64
import hashlib
import hmac
import json
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Literal

import jwt
from fastapi import Depends, Header
from pydantic import BaseModel

from .config import get_settings
from .errors import ApiError

Role = Literal["advisor", "manager", "technician", "warehouse", "accountant"]
ITERATIONS = 600_000
TOKEN_HOURS = 8


class User(BaseModel):
    username: str
    display_name: str
    role: Role
    technician_id: int | None = None


def hash_password(pw: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt, ITERATIONS)
    b64 = lambda b: base64.b64encode(b).decode()
    return f"pbkdf2_sha256${ITERATIONS}${b64(salt)}${b64(digest)}"


def verify_password(pw: str, stored: str) -> bool:
    try:
        _, iterations, salt, digest = stored.split("$")
        calc = hashlib.pbkdf2_hmac("sha256", pw.encode(), base64.b64decode(salt), int(iterations))
        return hmac.compare_digest(calc, base64.b64decode(digest))
    except (ValueError, TypeError):
        return False


def accounts_file() -> Path:
    return get_settings().accounts_path


def find_account(username: str) -> dict | None:
    path = accounts_file()
    if not path.exists():
        return None
    for acc in json.loads(path.read_text(encoding="utf-8")):
        if acc["username"].lower() == username.strip().lower():
            return acc
    return None


def create_token(user: User) -> str:
    payload = {"sub": user.username, "name": user.display_name, "role": user.role,
               "tid": user.technician_id,
               "exp": datetime.now(timezone.utc) + timedelta(hours=TOKEN_HOURS)}
    return jwt.encode(payload, get_settings().jwt_secret, algorithm="HS256")


def current_user(authorization: str | None = Header(default=None)) -> User:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise ApiError(401, "AUTH", "Please sign in.")
    try:
        p = jwt.decode(authorization[7:], get_settings().jwt_secret, algorithms=["HS256"])
        return User(username=p["sub"], display_name=p["name"], role=p["role"], technician_id=p.get("tid"))
    except (jwt.PyJWTError, KeyError, ValueError):
        raise ApiError(401, "AUTH", "Your session has expired. Please sign in again.")


def require_roles(*roles: str):
    """Dependency: the signed-in user must hold one of `roles` (manager always passes)."""
    def check(user: User = Depends(current_user)) -> User:
        if user.role != "manager" and user.role not in roles:
            raise ApiError(403, "FORBIDDEN", "Your role cannot do this.")
        return user
    return check

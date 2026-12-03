"""Shared fixtures for the PitStop API tests.

The tests run against the Docker MySQL from docker-compose.yml. The seed file
(sql/02_data_seed.sql) is executed - never modified - to reset the data.
"""
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "api"))

SEED = REPO / "sql" / "02_data_seed.sql"


def reload_seed() -> None:
    result = subprocess.run(
        ["docker", "compose", "exec", "-T", "db", "sh", "-c",
         'mysql --default-character-set=utf8mb4 -uroot -p"$MYSQL_ROOT_PASSWORD" pitstop'],
        input=SEED.read_bytes(), cwd=REPO, capture_output=True,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.decode("utf-8", "replace"))


@pytest.fixture(scope="module")
def reset_db():
    reload_seed()
    yield


@pytest.fixture(scope="session")
def client():
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app) as c:
        yield c


@pytest.fixture
def sql():
    """Run one statement on the test DB and commit; returns fetched rows."""
    from app.db import connect

    def run(statement: str, params=()):
        conn = connect()
        try:
            with conn.cursor() as cur:
                cur.execute(statement, params)
                rows = cur.fetchall()
            conn.commit()
            return rows
        finally:
            conn.close()
    return run


@pytest.fixture(scope="session")
def headers():
    """headers(role, technician_id=None) -> Authorization header with a fresh token."""
    from app.auth import User, create_token

    def make(role: str, technician_id: int | None = None) -> dict:
        user = User(username=f"test-{role}", display_name=f"Test {role}", role=role,
                    technician_id=technician_id)
        return {"Authorization": f"Bearer {create_token(user)}"}
    return make

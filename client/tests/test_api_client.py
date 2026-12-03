import pytest
import requests

from ui.api import ApiClient, ApiFailure


class FakeResponse:
    def __init__(self, status, body=None):
        import json
        self.status_code, self._body = status, body
        self.content = json.dumps(body).encode() if body is not None else b""
        self.headers = {"content-type": "application/json"}

    def json(self):
        if self._body is None:
            raise ValueError("no json")
        return self._body

    @property
    def ok(self):
        return 200 <= self.status_code < 300


def test_api_client_raises_api_failure_with_code(monkeypatch):
    def fake(self, method, url, **kw):
        return FakeResponse(409, {"code": "BR-01", "message": "Not enough stock (2 left)", "detail": "x"})
    monkeypatch.setattr(requests.Session, "request", fake)
    with pytest.raises(ApiFailure) as e:
        ApiClient("http://api", "tok").post("/orders/1/parts", {"part_id": 1, "quantity_used": 3})
    assert (e.value.status, e.value.code, e.value.message) == (409, "BR-01", "Not enough stock (2 left)")


def test_api_client_sends_bearer_token(monkeypatch):
    seen = {}

    def fake(self, method, url, **kw):
        seen.update(kw.get("headers") or {}, url=url, method=method)
        return FakeResponse(200, {"ok": True})
    monkeypatch.setattr(requests.Session, "request", fake)
    assert ApiClient("http://api/", "tok").get("/health") == {"ok": True}
    assert seen["Authorization"] == "Bearer tok" and seen["url"] == "http://api/health"


def test_api_client_offline(monkeypatch):
    def fake(self, method, url, **kw):
        raise requests.ConnectionError("down")
    monkeypatch.setattr(requests.Session, "request", fake)
    with pytest.raises(ApiFailure) as e:
        ApiClient("http://api", None).get("/health")
    assert e.value.status == 0 and e.value.code == "OFFLINE"


def test_api_client_non_json_error(monkeypatch):
    monkeypatch.setattr(requests.Session, "request", lambda self, m, u, **kw: FakeResponse(502))
    with pytest.raises(ApiFailure) as e:
        ApiClient("http://api", None).get("/x")
    assert e.value.status == 502 and e.value.message


def test_delete_204_returns_none(monkeypatch):
    monkeypatch.setattr(requests.Session, "request", lambda self, m, u, **kw: FakeResponse(204))
    assert ApiClient("http://api", "t").delete("/parts/1") is None

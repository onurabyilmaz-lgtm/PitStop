def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "db": "ok"}


def test_validation_error_uses_error_body():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from pydantic import BaseModel
    from app.errors import install_handlers

    class Body(BaseModel):
        quantity: int

    app = FastAPI()
    install_handlers(app)

    @app.post("/x")
    def x(b: Body):
        return b

    r = TestClient(app).post("/x", json={"quantity": "many"})
    assert r.status_code == 422
    body = r.json()
    assert body["code"] == "VALIDATION"
    assert "quantity" in body["message"]

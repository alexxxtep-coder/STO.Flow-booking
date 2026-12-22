from fastapi.testclient import TestClient

from app.main import app


def test_health_endpoint():
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_root_endpoint():
    with TestClient(app) as client:
        response = client.get("/")
    assert response.status_code == 200
    assert response.json()["product"] == "STO.Flow booking"


def test_admin_api_requires_key():
    with TestClient(app) as client:
        response = client.get("/admin/shops")
    assert response.status_code == 401


def test_webhook_rejects_missing_secret():
    with TestClient(app) as client:
        response = client.post("/telegram/webhook", json={})
    assert response.status_code == 403

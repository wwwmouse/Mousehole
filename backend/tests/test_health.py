from __future__ import annotations

from fastapi.testclient import TestClient

from app.core.version import APP_VERSION


def test_health(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["app"] == "mousehole"
    assert body["version"] == APP_VERSION

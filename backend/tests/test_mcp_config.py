from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import clear_settings_cache
from app.modules.mcp import config as mcp_config
from app.modules.mcp import service as mcp_service


@pytest.fixture(autouse=True)
def isolated_mcp_data_dir(test_data_root: Path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(test_data_root))
    clear_settings_cache()
    yield
    clear_settings_cache()


def test_mcp_presets_endpoint(client: TestClient) -> None:
    resp = client.get("/api/v1/mcp/presets")
    assert resp.status_code == 200
    presets = resp.json()
    ids = {item["id"] for item in presets}
    assert {"custom_http", "custom_stdio", "fetch", "sqlite", "tavily_http"} <= ids


def test_mcp_server_crud_and_secret_masking(client: TestClient) -> None:
    create_resp = client.post(
        "/api/v1/mcp/servers",
        json={
            "name": "My Search",
            "description": "Search connector",
            "transport": "streamable_http",
            "url": "http://127.0.0.1:9001/mcp",
            "headers": {"Authorization": "Bearer super-secret-token-9999"},
            "timeout_seconds": 25,
        },
    )
    assert create_resp.status_code == 201
    server = create_resp.json()
    server_id = server["id"]
    assert "super-secret-token-9999" not in str(server)
    assert server["headers_masked"]["Authorization"].startswith("••••••••")
    assert server["headers_masked"]["Authorization"].endswith("9999")

    # Duplicate name returns 409
    dup = client.post(
        "/api/v1/mcp/servers",
        json={
            "name": "my search",
            "transport": "streamable_http",
            "url": "http://127.0.0.1:9002/mcp",
        },
    )
    assert dup.status_code == 409

    # Updating with blank header value preserves existing stored secret
    patch_resp = client.patch(
        f"/api/v1/mcp/servers/{server_id}",
        json={
            "description": "Updated desc",
            "headers": {"Authorization": "", "X-Custom": "abc123456789"},
        },
    )
    assert patch_resp.status_code == 200
    updated = patch_resp.json()
    assert updated["description"] == "Updated desc"
    raw = mcp_config.get_raw_server(server_id)
    assert raw is not None
    assert raw["headers"]["Authorization"] == "Bearer super-secret-token-9999"
    assert raw["headers"]["X-Custom"] == "abc123456789"

    # Explicit clear_headers removes stored key
    clear_resp = client.patch(
        f"/api/v1/mcp/servers/{server_id}",
        json={"clear_headers": ["Authorization"]},
    )
    assert clear_resp.status_code == 200
    assert "Authorization" not in clear_resp.json()["headers_masked"]
    assert "X-Custom" in clear_resp.json()["headers_masked"]

    # Delete server
    del_resp = client.delete(f"/api/v1/mcp/servers/{server_id}")
    assert del_resp.status_code == 204
    assert client.get(f"/api/v1/mcp/servers/{server_id}").status_code == 404


def test_mcp_server_validation_and_policy_override(client: TestClient) -> None:
    # Invalid scheme
    bad_url = client.post(
        "/api/v1/mcp/servers",
        json={
            "name": "Bad HTTP",
            "transport": "streamable_http",
            "url": "file:///etc/passwd",
        },
    )
    assert bad_url.status_code == 422

    # Missing command for stdio
    bad_stdio = client.post(
        "/api/v1/mcp/servers",
        json={"name": "Bad Stdio", "transport": "stdio", "command": "   "},
    )
    assert bad_stdio.status_code == 422

    created = client.post(
        "/api/v1/mcp/servers",
        json={
            "name": "Demo",
            "transport": "stdio",
            "command": "python",
            "args": ["-m", "demo_mcp"],
            "env": {"API_KEY": "my-stdio-secret"},
        },
    ).json()
    assert "my-stdio-secret" not in str(created)
    assert "API_KEY" in created["env_masked"]

    # Seed discovered tools directly in raw config to test policy API
    raw = mcp_config.get_raw_server(created["id"])
    assert raw is not None
    raw["cached_tools"] = [
        {
            "name": "read_doc",
            "description": "Read a doc",
            "input_schema": {"type": "object", "properties": {}},
            "annotations": {"read_only": True, "destructive": False},
        },
        {
            "name": "write_doc",
            "description": "Write a doc",
            "input_schema": {"type": "object", "properties": {}},
            "annotations": {"read_only": False},
        },
        {
            "name": "mystery_tool",
            "description": "No hints",
            "input_schema": {"type": "object", "properties": {}},
            "annotations": {},
        },
    ]
    mcp_config.save_server(raw)

    fetched = client.get(f"/api/v1/mcp/servers/{created['id']}").json()
    by_name = {item["name"]: item for item in fetched["tools"]}
    assert by_name["read_doc"]["default_policy"] == "allow"
    assert by_name["read_doc"]["risk_level"] == "read_only"
    assert by_name["write_doc"]["default_policy"] == "ask"
    assert by_name["write_doc"]["risk_level"] == "write"
    assert by_name["mystery_tool"]["default_policy"] == "ask"
    assert by_name["mystery_tool"]["risk_level"] == "unknown"

    # Override mystery_tool to deny
    deny_resp = client.patch(
        f"/api/v1/mcp/servers/{created['id']}/tools/mystery_tool",
        json={"policy": "deny"},
    )
    assert deny_resp.status_code == 200
    assert deny_resp.json()["enabled_tool_count"] == 2
    callable_names = {item["raw_tool_name"] for item in mcp_service.list_callable_tools()}
    assert callable_names == {"read_doc", "write_doc"}

    # Reset policy to default
    reset_resp = client.patch(
        f"/api/v1/mcp/servers/{created['id']}/tools/mystery_tool",
        json={"policy": None},
    )
    assert reset_resp.status_code == 200
    mystery = next(t for t in reset_resp.json()["tools"] if t["name"] == "mystery_tool")
    assert mystery["override_policy"] is None
    assert mystery["effective_policy"] == "ask"

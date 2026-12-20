from __future__ import annotations

from fastapi.testclient import TestClient

from app.modules.model import config as provider_config
from app.modules.model import service as model_service


def test_default_model_lifecycle_and_resolution(
    client: TestClient, test_data_root, monkeypatch
) -> None:
    cfg_file = test_data_root / "provider_config.json"
    monkeypatch.setattr(provider_config, "config_path", lambda: cfg_file)

    # 未配置任何 Provider 时默认模型为空
    empty = client.get("/api/v1/models/default")
    assert empty.status_code == 200
    assert empty.json() == {"provider": None, "model": None, "explicit": False}

    # 配置 deepseek 和 ollama 后，未显式设置前按自动回退返回 explicit=False
    client.put(
        "/api/v1/providers/deepseek",
        json={"api_key": "sk-test-1234", "models": ["deepseek-flash", "deepseek-v4-pro"]},
    )
    client.put(
        "/api/v1/providers/ollama",
        json={"base_url": "http://127.0.0.1:11434", "models": ["qwen2.5:3b"]},
    )
    fallback = client.get("/api/v1/models/default")
    assert fallback.status_code == 200
    assert fallback.json() == {
        "provider": "deepseek",
        "model": "deepseek-flash",
        "explicit": False,
    }

    # 显式设为 ollama / qwen2.5:3b
    updated = client.put(
        "/api/v1/models/default",
        json={"provider": "ollama", "model": "qwen2.5:3b"},
    )
    assert updated.status_code == 200
    assert updated.json() == {
        "provider": "ollama",
        "model": "qwen2.5:3b",
        "explicit": True,
    }

    # 更新 provider 配置不应覆盖已保存的 default
    client.put(
        "/api/v1/providers/deepseek",
        json={"api_key": "sk-test-5678"},
    )
    resolved_provider, resolved_model, _ = model_service.resolve_model(None, None)
    assert (resolved_provider, resolved_model) == ("ollama", "qwen2.5:3b")

    # 设为不存在的模型应返回 422
    bad = client.put(
        "/api/v1/models/default",
        json={"provider": "ollama", "model": "non-existent-model"},
    )
    assert bad.status_code == 422


def test_non_chat_models_are_filtered_from_providers_and_models(
    client: TestClient, test_data_root, monkeypatch
) -> None:
    cfg_file = test_data_root / "provider_config.json"
    monkeypatch.setattr(provider_config, "config_path", lambda: cfg_file)

    client.put(
        "/api/v1/providers/ollama",
        json={
            "base_url": "http://127.0.0.1:11434",
            "models": [
                "bge-m3:latest",
                "qwen3-vl:4b-instruct",
                "nomic-embed-text:latest",
                "qwen2.5:3b",
                "gemma4:e4b",
            ],
            "default_model": "bge-m3:latest",
        },
    )

    models_resp = client.get("/api/v1/models").json()
    ollama_models = [item["model"] for item in models_resp if item["provider"] == "ollama"]
    assert ollama_models == ["qwen2.5:3b", "gemma4:e4b"]

    providers_resp = client.get("/api/v1/providers").json()
    ollama_cfg = next(item for item in providers_resp if item["name"] == "ollama")
    assert ollama_cfg["models"] == ["qwen2.5:3b", "gemma4:e4b"]
    assert ollama_cfg["default_model"] == "qwen2.5:3b"

    # 不允许把被过滤的系统模型设为全局默认
    bad_default = client.put(
        "/api/v1/models/default",
        json={"provider": "ollama", "model": "qwen3-vl:4b-instruct"},
    )
    assert bad_default.status_code == 422


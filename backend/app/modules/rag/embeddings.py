# 模块职责：Embedding 客户端，同时支持 Ollama（/embed、/embeddings）与标准 OpenAI /v1/embeddings 协议。
# 对外函数：
# - embed_texts(texts)：把文本批量转成向量；失败显式抛 ProviderError。
# 对外类型：
# - EmbeddingConfig：协议、地址、模型、API Key、超时配置。
from __future__ import annotations

import threading
from dataclasses import dataclass
from typing import Any

import httpx

from app.shared.exceptions import ProviderError

_DEFAULT_LIMITS = httpx.Limits(max_connections=16, max_keepalive_connections=8)
_shared_client: httpx.Client | None = None
_shared_client_lock = threading.Lock()


def get_shared_client() -> httpx.Client:
    """Return a process-wide pooled httpx.Client for synchronous embedding calls."""
    global _shared_client
    with _shared_client_lock:
        if _shared_client is None or _shared_client.is_closed:
            _shared_client = httpx.Client(limits=_DEFAULT_LIMITS)
        return _shared_client


def close_shared_client() -> None:
    """Close and reset the shared embedding HTTP client pool on shutdown."""
    global _shared_client
    with _shared_client_lock:
        client = _shared_client
        _shared_client = None
    if client is not None and not client.is_closed:
        client.close()


@dataclass(frozen=True)
class EmbeddingConfig:
    base_url: str = "http://127.0.0.1:11434/api"
    model: str = "bge-m3"
    timeout_seconds: float = 120.0
    protocol: str = "ollama"  # ollama | openai
    api_key: str = ""

    @classmethod
    def from_settings(cls) -> "EmbeddingConfig":
        from app.modules.model import runtime_services

        cfg = runtime_services.get_embedding_config()
        return cls(
            base_url=cfg["base_url"],
            model=cfg["model"],
            timeout_seconds=cfg["timeout_seconds"],
            protocol=cfg["protocol"],
            api_key=cfg["api_key"],
        )


class EmbeddingClient:
    def __init__(
        self,
        config: EmbeddingConfig | None = None,
        *,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.config = config or EmbeddingConfig.from_settings()
        if transport is None:
            self._client = get_shared_client()
            self._owns_client = False
        else:
            self._client = httpx.Client(
                timeout=self.config.timeout_seconds,
                transport=transport,
            )
            self._owns_client = True

    def close(self) -> None:
        if self._owns_client and not self._client.is_closed:
            self._client.close()

    def __enter__(self) -> "EmbeddingClient":
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def _headers(self) -> dict[str, str]:
        if self.config.api_key:
            return {"Authorization": f"Bearer {self.config.api_key}"}
        return {}

    def _post(self, path: str, payload: dict[str, Any]) -> httpx.Response:
        url = self.config.base_url.rstrip("/") + path
        try:
            return self._client.post(
                url,
                json=payload,
                headers=self._headers(),
                timeout=self.config.timeout_seconds,
            )
        except httpx.TimeoutException as exc:
            raise ProviderError(
                "Embedding 请求超时",
                transient=True,
                details={"model": self.config.model, "url": url},
            ) from exc
        except httpx.RequestError as exc:
            raise ProviderError(
                f"无法连接 embedding 服务：{exc.__class__.__name__}",
                transient=True,
                details={"model": self.config.model, "url": url},
            ) from exc

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        if self.config.protocol == "openai":
            return self._embed_openai(texts)
        payload = {"model": self.config.model, "input": texts}
        response = self._post("/embed", payload)
        # 兼容旧版 Ollama：/api/embed 不存在时逐条调用 /api/embeddings。
        if response.status_code == 404:
            return [self._embed_one(text) for text in texts]
        if response.status_code >= 400:
            raise ProviderError(
                f"Embedding 返回 HTTP {response.status_code}：{response.text[:300]}",
                details={"model": self.config.model},
            )
        try:
            body = response.json()
            vectors = body.get("embeddings")
            if vectors is None and "embedding" in body:
                vectors = [body["embedding"]]
        except (ValueError, AttributeError) as exc:
            raise ProviderError(
                "Embedding 响应不是合法 JSON",
                details={"model": self.config.model},
            ) from exc
        if not isinstance(vectors, list) or len(vectors) != len(texts):
            raise ProviderError(
                "Embedding 返回数量与输入不一致",
                details={
                    "model": self.config.model,
                    "expected": len(texts),
                    "actual": len(vectors) if isinstance(vectors, list) else None,
                },
            )
        return [[float(x) for x in vec] for vec in vectors]

    def _embed_openai(self, texts: list[str]) -> list[list[float]]:
        payload = {"model": self.config.model, "input": texts}
        response = self._post("/embeddings", payload)
        if response.status_code >= 400:
            raise ProviderError(
                f"Embedding 返回 HTTP {response.status_code}：{response.text[:300]}",
                details={"model": self.config.model},
            )
        try:
            body = response.json()
            items = body.get("data")
        except (ValueError, AttributeError) as exc:
            raise ProviderError(
                "Embedding 响应不是合法 JSON",
                details={"model": self.config.model},
            ) from exc
        if not isinstance(items, list) or len(items) != len(texts):
            raise ProviderError(
                "Embedding 返回数量与输入不一致",
                details={
                    "model": self.config.model,
                    "expected": len(texts),
                    "actual": len(items) if isinstance(items, list) else None,
                },
            )
        ordered = sorted(
            items,
            key=lambda item: int(item.get("index", 0)) if isinstance(item, dict) else 0,
        )
        vectors: list[list[float]] = []
        for item in ordered:
            vec = item.get("embedding") if isinstance(item, dict) else None
            if not isinstance(vec, list):
                raise ProviderError(
                    "Embedding 响应缺少 embedding 数组",
                    details={"model": self.config.model},
                )
            vectors.append([float(x) for x in vec])
        return vectors

    def _embed_one(self, text: str) -> list[float]:
        response = self._post(
            "/embeddings", {"model": self.config.model, "prompt": text}
        )
        if response.status_code >= 400:
            raise ProviderError(
                f"Embedding 返回 HTTP {response.status_code}：{response.text[:300]}",
                details={"model": self.config.model},
            )
        try:
            vector = response.json().get("embedding")
        except (ValueError, AttributeError) as exc:
            raise ProviderError(
                "Embedding 响应不是合法 JSON",
                details={"model": self.config.model},
            ) from exc
        if not isinstance(vector, list):
            raise ProviderError(
                "Embedding 响应缺少 embedding",
                details={"model": self.config.model},
            )
        return [float(x) for x in vector]

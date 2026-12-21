# 模块职责：Ollama 本地 embedding 客户端。
# 对外函数：
# - embed_texts(texts)：把文本批量转成向量；失败显式抛 ProviderError。
# 对外类型：
# - EmbeddingConfig：地址、模型、超时配置。
from __future__ import annotations

import threading
from dataclasses import dataclass
from typing import Any

import httpx

from app.core.config import get_settings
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

    @classmethod
    def from_settings(cls) -> "EmbeddingConfig":
        settings = get_settings()
        return cls(
            base_url=settings.rag_embedding_base_url,
            model=settings.rag_embedding_model,
            timeout_seconds=settings.rag_embedding_timeout_seconds,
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

    def _post(self, path: str, payload: dict[str, Any]) -> httpx.Response:
        url = self.config.base_url.rstrip("/") + path
        try:
            return self._client.post(
                url, json=payload, timeout=self.config.timeout_seconds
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
            raise ProviderError("Embedding 返回格式异常") from exc
        if not isinstance(vectors, list) or len(vectors) != len(texts):
            raise ProviderError(
                "Embedding 返回数量与输入不一致",
                details={"expected": len(texts), "actual": len(vectors or [])},
            )
        result: list[list[float]] = []
        for vector in vectors:
            if not isinstance(vector, list) or not vector:
                raise ProviderError("Embedding 返回空向量")
            result.append([float(value) for value in vector])
        return result

    def _embed_one(self, text: str) -> list[float]:
        response = self._post(
            "/embeddings",
            {"model": self.config.model, "prompt": text},
        )
        if response.status_code >= 400:
            raise ProviderError(
                f"Embedding 返回 HTTP {response.status_code}：{response.text[:300]}",
                details={"model": self.config.model},
            )
        try:
            vector = response.json().get("embedding")
        except (ValueError, AttributeError) as exc:
            raise ProviderError("Embedding 返回格式异常") from exc
        if not isinstance(vector, list) or not vector:
            raise ProviderError("Embedding 返回空向量")
        return [float(value) for value in vector]


def embed_texts(texts: list[str]) -> list[list[float]]:
    with EmbeddingClient() as client:
        return client.embed_texts(texts)

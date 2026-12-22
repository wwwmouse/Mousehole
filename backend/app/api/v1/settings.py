# 接口职责：运行时 Embedding 与 OCR 热配置读写（免改 .env 重启容器）。
from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.api.deps import DbSession
from app.modules.model import runtime_services
from app.modules.rag.models import FileChunk

router = APIRouter()


class EmbeddingServiceRead(BaseModel):
    protocol: str
    base_url: str
    model: str
    masked_key: str
    has_key: bool
    timeout_seconds: float
    overridden: bool = False


class OcrServiceRead(BaseModel):
    enabled: bool
    base_url: str
    model: str
    masked_key: str
    has_key: bool
    timeout_seconds: float
    max_tokens: int
    overridden: bool = False


class RuntimeServicesRead(BaseModel):
    embedding: EmbeddingServiceRead
    ocr: OcrServiceRead


class EmbeddingServiceUpdate(BaseModel):
    protocol: str | None = None
    base_url: str | None = None
    model: str | None = None
    api_key: str | None = None
    timeout_seconds: float | None = Field(default=None, ge=1, le=600)


class OcrServiceUpdate(BaseModel):
    enabled: bool | None = None
    base_url: str | None = None
    model: str | None = None
    api_key: str | None = None
    timeout_seconds: float | None = Field(default=None, ge=1, le=600)
    max_tokens: int | None = Field(default=None, ge=256, le=32768)


class RuntimeServicesUpdate(BaseModel):
    embedding: EmbeddingServiceUpdate | None = None
    ocr: OcrServiceUpdate | None = None


class RuntimeServicesUpdateResult(RuntimeServicesRead):
    embedding_changed: bool = False
    indexed_file_count: int = 0


@router.get("/services", response_model=RuntimeServicesRead)
def get_runtime_services() -> RuntimeServicesRead:
    return RuntimeServicesRead(**runtime_services.get_public_services())


@router.put("/services", response_model=RuntimeServicesUpdateResult)
def update_runtime_services(
    payload: RuntimeServicesUpdate, db: DbSession
) -> RuntimeServicesUpdateResult:
    data, embedding_changed = runtime_services.update_services(
        payload.model_dump(exclude_unset=True)
    )
    indexed_file_count = int(
        db.scalar(select(func.count(func.distinct(FileChunk.file_id)))) or 0
    )
    return RuntimeServicesUpdateResult(
        embedding=EmbeddingServiceRead(**data["embedding"]),
        ocr=OcrServiceRead(**data["ocr"]),
        embedding_changed=embedding_changed,
        indexed_file_count=indexed_file_count,
    )

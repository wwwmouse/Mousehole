# 模块职责：Provider/模型相关 API DTO。

from __future__ import annotations

from pydantic import BaseModel, Field


class ProviderRead(BaseModel):
    name: str
    label: str = ""
    kind: str
    base_url: str
    configured: bool
    masked_key: str
    models: list[str] = Field(default_factory=list)
    default_model: str | None = None
    is_builtin: bool = True


class ProviderCreate(BaseModel):
    name: str = Field(min_length=2, max_length=49)
    label: str | None = Field(default=None, max_length=80)
    base_url: str = Field(min_length=1, max_length=500)
    api_key: str = ""
    models: list[str] = Field(default_factory=list)
    default_model: str | None = None


class ProviderTemplateRead(BaseModel):
    name: str
    label: str
    base_url: str
    models: list[str] = Field(default_factory=list)


class ProviderUpdate(BaseModel):
    label: str | None = None
    api_key: str | None = None
    base_url: str | None = None
    models: list[str] | None = None
    default_model: str | None = None


class ProviderTestResult(BaseModel):
    ok: bool
    message: str


class ModelInfo(BaseModel):
    provider: str
    model: str
    label: str


class DefaultModelRead(BaseModel):
    provider: str | None = None
    model: str | None = None
    explicit: bool = False


class DefaultModelUpdate(BaseModel):
    provider: str = Field(min_length=1)
    model: str = Field(min_length=1)

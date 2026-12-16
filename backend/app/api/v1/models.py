# 接口职责：列出已配置 Provider 下的可用模型。

from __future__ import annotations

from fastapi import APIRouter

from app.modules.model import service as model_service
from app.modules.model.schemas import (
    DefaultModelRead,
    DefaultModelUpdate,
    ModelInfo,
)

router = APIRouter()


@router.get("", response_model=list[ModelInfo])
def list_models() -> list[ModelInfo]:
    return [ModelInfo(**item) for item in model_service.list_models()]


@router.get("/default", response_model=DefaultModelRead)
def get_default_model() -> DefaultModelRead:
    return DefaultModelRead(**model_service.get_default_model())


@router.put("/default", response_model=DefaultModelRead)
def update_default_model(payload: DefaultModelUpdate) -> DefaultModelRead:
    return DefaultModelRead(
        **model_service.set_default_model(payload.provider, payload.model)
    )

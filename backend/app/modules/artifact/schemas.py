from __future__ import annotations

import uuid
from datetime import datetime

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class ArtifactRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    series_id: uuid.UUID
    source_type: str
    source_message_id: uuid.UUID | None
    citations: list[dict[str, Any]] | None = None
    version: int
    title: str
    content_type: str
    content: str | None
    storage_key: str | None
    created_at: datetime


class ArtifactSeriesRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    task_id: uuid.UUID
    title: str
    description: str | None
    current_artifact_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


class ArtifactSeriesDetail(ArtifactSeriesRead):
    artifacts: list[ArtifactRead] = []


class SeriesUpdate(BaseModel):
    title: str = Field(min_length=1, max_length=300)


class SeriesCurrentUpdate(BaseModel):
    artifact_id: uuid.UUID


class ArtifactVersionCreate(BaseModel):
    content: str = Field(min_length=1)
    title: str | None = Field(default=None, max_length=300)
    source_type: Literal["manual", "chat"] = "manual"
    citations: list[dict[str, Any]] | None = None


class ArtifactFromMessageCreate(BaseModel):
    message_id: uuid.UUID
    title: str | None = Field(default=None, max_length=300)
    series_title: str | None = Field(default=None, max_length=300)


class ArtifactRewriteRequest(BaseModel):
    selected_text: str = Field(min_length=1, max_length=20000)
    instruction: str = Field(min_length=1, max_length=2000)
    selection_start: int | None = Field(default=None, ge=0)
    selection_end: int | None = Field(default=None, ge=0)


class ArtifactRewriteResponse(BaseModel):
    original_text: str
    rewritten_text: str
    merged_content: str
    provider: str
    model: str


class ArtifactIndexItem(BaseModel):
    id: uuid.UUID
    series_id: uuid.UUID
    series_title: str
    task_id: uuid.UUID
    task_title: str
    project_id: uuid.UUID | None
    project_name: str | None
    version: int
    title: str
    source_type: str
    content_type: str
    created_at: datetime

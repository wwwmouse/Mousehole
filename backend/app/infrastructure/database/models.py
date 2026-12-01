# 模块职责：集中导入全部 ORM 模型，让 Alembic 与 create_all 看到完整元数据。
# 新增表时必须在这里 import，否则迁移会漏表。

"""Import every model so Alembic and create_all see the full metadata."""

from app.infrastructure.database.base import Base
from app.modules.artifact.models import Artifact, ArtifactSeries
from app.modules.conversation.models import Conversation, Message
from app.modules.skill.models import Skill, SkillFile, TaskSkill  # noqa: F401
from app.modules.execution.models import (
    Execution,
    ExecutionFileSnapshot,
    ExecutionStep,
)
from app.modules.file.models import File, ProjectFile, TaskFileOverride
from app.modules.file.profile_models import FileProfile
from app.modules.ocr.models import FilePage, OcrJob
from app.modules.project.models import Project
from app.modules.rag.models import ChunkEmbedding, FileChunk, IndexJob
from app.modules.task.models import Task
from app.modules.workspace.models import Workspace

__all__ = [
    "Artifact",
    "ArtifactSeries",
    "Base",
    "ChunkEmbedding",
    "Conversation",
    "Execution",
    "ExecutionFileSnapshot",
    "ExecutionStep",
    "File",
    "FileChunk",
    "FileProfile",
    "FilePage",
    "IndexJob",
    "Message",
    "OcrJob",
    "Project",
    "ProjectFile",
    "Task",
    "TaskFileOverride",
    "Workspace",
]

# 模块职责：状态与角色的字符串枚举；数据库用 VARCHAR + CHECK 约束落库。
# 对外类型：ProjectStatus / TaskStatus / FileStatus / MessageRole / ...

from __future__ import annotations

from enum import StrEnum


class ProjectStatus(StrEnum):
    ACTIVE = "active"
    ARCHIVED = "archived"


class TaskStatus(StrEnum):
    ACTIVE = "active"
    COMPLETED = "completed"
    ARCHIVED = "archived"


class FileStatus(StrEnum):
    ACTIVE = "active"
    DELETED = "deleted"


class MessageRole(StrEnum):
    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"


class FileOverrideAction(StrEnum):
    INCLUDE = "include"
    EXCLUDE = "exclude"


class ChunkKind(StrEnum):
    """切片来源：自动分块 / 人工新增 / 人工 QA 补丁。"""

    AUTO = "auto"
    MANUAL = "manual"
    QA = "qa"


class ChunkBlockType(StrEnum):
    """切片对应的 Markdown 结构类型。"""

    PARAGRAPH = "paragraph"
    LIST = "list"
    TABLE = "table"
    CODE = "code"
    MATH = "math"
    TABLE_PAGE = "table_page"
    MIXED = "mixed"


class KnowledgeJobStatus(StrEnum):
    """知识库索引任务状态；pending 即排队中。"""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class KnowledgeStage(StrEnum):
    """知识库流水线阶段；unknown 仅用于迁移前遗留任务。"""

    QUEUED = "queued"
    PREPARE_PAGES = "prepare_pages"
    NORMALIZE = "normalize"
    CHUNK = "chunk"
    EMBED = "embed"
    DONE = "done"
    UNKNOWN = "unknown"


PROJECT_STATUSES = tuple(status.value for status in ProjectStatus)
TASK_STATUSES = tuple(status.value for status in TaskStatus)
FILE_STATUSES = tuple(status.value for status in FileStatus)
OVERRIDE_ACTIONS = tuple(action.value for action in FileOverrideAction)
MESSAGE_ROLES = tuple(role.value for role in MessageRole)
CHUNK_KINDS = tuple(item.value for item in ChunkKind)
CHUNK_BLOCK_TYPES = tuple(item.value for item in ChunkBlockType)
KNOWLEDGE_JOB_STATUSES = tuple(item.value for item in KnowledgeJobStatus)
KNOWLEDGE_STAGES = tuple(item.value for item in KnowledgeStage)

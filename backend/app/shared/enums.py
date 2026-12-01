# 模块职责：状态与角色的字符串枚举；数据库用 VARCHAR + CHECK 约束落库。
# 对外类型：ProjectStatus / TaskStatus / FileStatus / ExecutionStatus / ...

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


class ExecutionStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ExecutionStepStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


class SnapshotSourceType(StrEnum):
    PROJECT_INHERITED = "project_inherited"
    TASK_ADDED = "task_added"
    SKILL_ASSET = "skill_asset"


class SnapshotUsageMode(StrEnum):
    DIRECT = "direct"
    SUMMARIZED = "summarized"


class MessageRole(StrEnum):
    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"


class FileOverrideAction(StrEnum):
    INCLUDE = "include"
    EXCLUDE = "exclude"


class FileDocType(StrEnum):
    """知识库文档类型：由 LLM 打标，允许人工修改。"""

    TEACHING_MATERIAL = "teaching_material"
    POLICY = "policy"
    FINANCE = "finance"
    CONTRACT = "contract"
    REPORT = "report"
    NOTES = "notes"
    PAPER = "paper"
    OTHER = "other"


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
    TAG = "tag"
    DONE = "done"
    UNKNOWN = "unknown"


class ProfileMetaStatus(StrEnum):
    """文档标签抽取状态；skipped 表示未配置模型，不影响索引。"""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


PROJECT_STATUSES = tuple(status.value for status in ProjectStatus)
TASK_STATUSES = tuple(status.value for status in TaskStatus)
FILE_STATUSES = tuple(status.value for status in FileStatus)
OVERRIDE_ACTIONS = tuple(action.value for action in FileOverrideAction)
MESSAGE_ROLES = tuple(role.value for role in MessageRole)
EXECUTION_STATUSES = tuple(status.value for status in ExecutionStatus)
EXECUTION_STEP_STATUSES = tuple(status.value for status in ExecutionStepStatus)
SNAPSHOT_SOURCE_TYPES = tuple(item.value for item in SnapshotSourceType)
SNAPSHOT_USAGE_MODES = tuple(item.value for item in SnapshotUsageMode)
FILE_DOC_TYPES = tuple(item.value for item in FileDocType)
CHUNK_KINDS = tuple(item.value for item in ChunkKind)
CHUNK_BLOCK_TYPES = tuple(item.value for item in ChunkBlockType)
KNOWLEDGE_JOB_STATUSES = tuple(item.value for item in KnowledgeJobStatus)
KNOWLEDGE_STAGES = tuple(item.value for item in KnowledgeStage)
PROFILE_META_STATUSES = tuple(item.value for item in ProfileMetaStatus)

# 模块职责：进程内工具调用人工审批协调器（配合 SSE 挂起与 REST 审批唤醒）。
# 约束：沿用 ADR-0002 单进程假设；超时或异常结束必须在 finally 清理待决记录。
from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass, field
from typing import Any, Literal

from app.core.config import get_settings
from app.core.logging import redact
from app.modules.conversation.tool_registry import RegisteredTool
from app.shared.exceptions import ConflictError, NotFoundError

ApprovalDecision = Literal["approved", "rejected", "timeout"]

_SENSITIVE_KEY_TOKENS = (
    "api_key",
    "apikey",
    "token",
    "secret",
    "password",
    "passwd",
    "authorization",
    "credential",
    "private_key",
)
_PREVIEW_STRING_LIMIT = 500


def sanitize_arguments(value: Any, *, _depth: int = 0) -> Any:
    """Return a safe preview copy of tool arguments without mutating originals."""
    if _depth > 6:
        return "…"
    if isinstance(value, dict):
        sanitized: dict[str, Any] = {}
        for k, v in value.items():
            key_str = str(k)
            lowered = key_str.lower()
            if any(tok in lowered for tok in _SENSITIVE_KEY_TOKENS):
                sanitized[key_str] = "***"
            else:
                sanitized[key_str] = sanitize_arguments(v, _depth=_depth + 1)
        return sanitized
    if isinstance(value, list):
        return [sanitize_arguments(item, _depth=_depth + 1) for item in value[:50]]
    if isinstance(value, str):
        cleaned = redact(value)
        if len(cleaned) > _PREVIEW_STRING_LIMIT:
            return cleaned[:_PREVIEW_STRING_LIMIT] + f"…（共 {len(value)} 字符）"
        return cleaned
    return value


@dataclass(frozen=True, slots=True)
class ApprovalResolution:
    decision: ApprovalDecision
    reason: str | None = None


@dataclass
class PendingApproval:
    id: str
    task_id: uuid.UUID
    tool_name: str
    display_name: str
    server_id: str | None
    server_name: str | None
    raw_tool_name: str
    risk_level: str
    preview_arguments: dict[str, Any]
    timeout_seconds: float
    event: asyncio.Event = field(default_factory=asyncio.Event)
    resolution: ApprovalResolution | None = None


class ApprovalManager:
    def __init__(self) -> None:
        self._pending: dict[str, PendingApproval] = {}

    def pending_count(self) -> int:
        return len(self._pending)

    def create(
        self,
        task_id: uuid.UUID,
        tool: RegisteredTool,
        arguments: dict[str, Any],
        *,
        timeout_seconds: float | None = None,
    ) -> PendingApproval:
        resolved_timeout = (
            float(timeout_seconds)
            if timeout_seconds is not None
            else float(get_settings().mcp_approval_timeout_seconds)
        )
        approval_id = uuid.uuid4().hex
        pending = PendingApproval(
            id=approval_id,
            task_id=task_id,
            tool_name=tool.exposed_name,
            display_name=tool.display_name,
            server_id=tool.server_id,
            server_name=tool.server_name,
            raw_tool_name=tool.raw_tool_name,
            risk_level=tool.risk_level,
            preview_arguments=sanitize_arguments(arguments),
            timeout_seconds=resolved_timeout,
        )
        self._pending[approval_id] = pending
        return pending

    async def wait(self, approval_id: str) -> ApprovalResolution:
        pending = self._pending.get(approval_id)
        if pending is None:
            return ApprovalResolution(decision="rejected", reason="审批请求已失效")
        try:
            await asyncio.wait_for(pending.event.wait(), timeout=pending.timeout_seconds)
            return pending.resolution or ApprovalResolution(decision="rejected")
        except TimeoutError:
            resolution = ApprovalResolution(decision="timeout", reason="等待人工审批超时")
            pending.resolution = resolution
            return resolution
        finally:
            self._pending.pop(approval_id, None)

    def resolve(
        self,
        task_id: uuid.UUID,
        approval_id: str,
        *,
        approved: bool,
        reason: str | None = None,
    ) -> ApprovalResolution:
        pending = self._pending.get(approval_id)
        if pending is None or pending.task_id != task_id:
            raise NotFoundError(
                "未找到待处理的审批请求（可能已超时或已完成）",
                details={"approval_id": approval_id},
            )
        if pending.resolution is not None:
            raise ConflictError(
                "该审批请求已处理",
                details={"approval_id": approval_id},
            )
        cleaned_reason = (reason or "").strip() or None
        resolution = ApprovalResolution(
            decision="approved" if approved else "rejected",
            reason=cleaned_reason,
        )
        pending.resolution = resolution
        pending.event.set()
        return resolution

    def cancel_pending(self, approval_id: str) -> None:
        pending = self._pending.pop(approval_id, None)
        if pending is not None and pending.resolution is None:
            pending.resolution = ApprovalResolution(decision="rejected", reason="对话流已取消")
            pending.event.set()


approval_manager = ApprovalManager()

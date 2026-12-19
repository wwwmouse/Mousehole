# 模块职责：MCP Server 连接器、工具元数据、策略与模板的 Pydantic v2 DTO。
from __future__ import annotations

from typing import Any, Literal
from urllib.parse import urlparse

from pydantic import BaseModel, Field, model_validator

TransportType = Literal["streamable_http", "stdio"]
ToolPolicy = Literal["allow", "ask", "deny"]
DefaultToolPolicy = Literal["allow", "ask"]
RiskLevel = Literal["read_only", "write", "destructive", "unknown"]


def validate_mcp_http_url(url: str) -> str:
    cleaned = url.strip()
    if not cleaned:
        raise ValueError("URL 不能为空")
    if any(ch in cleaned for ch in ("\r", "\n", "\t", "\x00")):
        raise ValueError("URL 含非法控制字符")
    parsed = urlparse(cleaned)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("仅支持合法的 http 或 https URL")
    return cleaned


class McpToolAnnotations(BaseModel):
    read_only: bool | None = None
    destructive: bool | None = None
    idempotent: bool | None = None
    open_world: bool | None = None


class McpDiscoveredToolRead(BaseModel):
    name: str
    description: str = ""
    input_schema: dict[str, Any] = Field(default_factory=dict)
    annotations: McpToolAnnotations = Field(default_factory=McpToolAnnotations)
    default_policy: DefaultToolPolicy = "ask"
    override_policy: ToolPolicy | None = None
    effective_policy: ToolPolicy = "ask"
    risk_level: RiskLevel = "unknown"


class McpServerCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=300)
    transport: TransportType
    enabled: bool = True
    url: str | None = Field(default=None, max_length=500)
    headers: dict[str, str] = Field(default_factory=dict)
    command: str | None = Field(default=None, max_length=200)
    args: list[str] = Field(default_factory=list, max_length=50)
    env: dict[str, str] = Field(default_factory=dict)
    timeout_seconds: float = Field(default=30.0, ge=3.0, le=300.0)

    @model_validator(mode="after")
    def _check_transport_fields(self) -> McpServerCreate:
        self.name = self.name.strip()
        if not self.name:
            raise ValueError("连接器名称不能为空")
        self.description = self.description.strip()
        if self.transport == "streamable_http":
            if not self.url:
                raise ValueError("Streamable HTTP 模式必须填写 URL")
            self.url = validate_mcp_http_url(self.url)
        else:
            if not self.command or not self.command.strip():
                raise ValueError("stdio 模式必须填写启动命令")
            self.command = self.command.strip()
            self.args = [str(item) for item in self.args]
        return self


class McpServerUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=300)
    transport: TransportType | None = None
    enabled: bool | None = None
    url: str | None = Field(default=None, max_length=500)
    headers: dict[str, str] | None = None
    clear_headers: list[str] = Field(default_factory=list)
    command: str | None = Field(default=None, max_length=200)
    args: list[str] | None = None
    env: dict[str, str] | None = None
    clear_env: list[str] = Field(default_factory=list)
    timeout_seconds: float | None = Field(default=None, ge=3.0, le=300.0)

    @model_validator(mode="after")
    def _clean_fields(self) -> McpServerUpdate:
        if self.name is not None:
            cleaned = self.name.strip()
            if not cleaned:
                raise ValueError("连接器名称不能为空")
            self.name = cleaned
        if self.description is not None:
            self.description = self.description.strip()
        if self.url is not None and self.url.strip():
            self.url = validate_mcp_http_url(self.url)
        if self.command is not None:
            self.command = self.command.strip()
        if self.args is not None:
            self.args = [str(item) for item in self.args]
        return self


class McpServerRead(BaseModel):
    id: str
    name: str
    description: str
    transport: TransportType
    enabled: bool
    url: str | None = None
    headers_masked: dict[str, str] = Field(default_factory=dict)
    command: str | None = None
    args: list[str] = Field(default_factory=list)
    env_masked: dict[str, str] = Field(default_factory=dict)
    timeout_seconds: float
    tools: list[McpDiscoveredToolRead] = Field(default_factory=list)
    tool_count: int = 0
    enabled_tool_count: int = 0
    last_checked_at: str | None = None
    last_error: str | None = None
    created_at: str
    updated_at: str


class McpTestResult(BaseModel):
    ok: bool
    message: str
    latency_ms: int
    tool_count: int
    tools: list[McpDiscoveredToolRead] = Field(default_factory=list)
    server: McpServerRead


class McpToolPolicyUpdate(BaseModel):
    policy: ToolPolicy | None = None


class McpPresetRead(BaseModel):
    id: str
    name: str
    description: str
    transport: TransportType
    url: str | None = None
    headers_template: list[str] = Field(default_factory=list)
    command: str | None = None
    args: list[str] = Field(default_factory=list)
    env_template: list[str] = Field(default_factory=list)
    hint: str = ""

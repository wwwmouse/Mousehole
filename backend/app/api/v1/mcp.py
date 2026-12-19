# 接口职责：MCP 外部连接器 CRUD、连通性测试与工具发现、逐工具信任策略管理。
from __future__ import annotations

from fastapi import APIRouter, Response, status

from app.modules.mcp import service as mcp_service
from app.modules.mcp.schemas import (
    McpPresetRead,
    McpServerCreate,
    McpServerRead,
    McpServerUpdate,
    McpTestResult,
    McpToolPolicyUpdate,
)

router = APIRouter()


@router.get("/presets", response_model=list[McpPresetRead])
def list_presets() -> list[McpPresetRead]:
    return mcp_service.list_presets()


@router.get("/servers", response_model=list[McpServerRead])
def list_servers() -> list[McpServerRead]:
    return mcp_service.list_servers()


@router.post("/servers", response_model=McpServerRead, status_code=status.HTTP_201_CREATED)
def create_server(payload: McpServerCreate) -> McpServerRead:
    return mcp_service.create_server(payload)


@router.get("/servers/{server_id}", response_model=McpServerRead)
def get_server(server_id: str) -> McpServerRead:
    return mcp_service.get_server(server_id)


@router.patch("/servers/{server_id}", response_model=McpServerRead)
def update_server(server_id: str, payload: McpServerUpdate) -> McpServerRead:
    return mcp_service.update_server(server_id, payload)


@router.delete("/servers/{server_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_server(server_id: str) -> Response:
    mcp_service.delete_server(server_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/servers/{server_id}/test", response_model=McpTestResult)
async def test_server(server_id: str) -> McpTestResult:
    return await mcp_service.test_and_discover(server_id)


@router.patch("/servers/{server_id}/tools/{tool_name}", response_model=McpServerRead)
def update_tool_policy(
    server_id: str,
    tool_name: str,
    payload: McpToolPolicyUpdate,
) -> McpServerRead:
    return mcp_service.update_tool_policy(server_id, tool_name, payload.policy)

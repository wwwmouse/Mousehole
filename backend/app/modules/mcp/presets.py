# 模块职责：内置常用 MCP Server 配置模板（仅用于前端一键填表，不自动启用）。
from __future__ import annotations

from app.modules.mcp.schemas import McpPresetRead

MCP_PRESETS: list[McpPresetRead] = [
    McpPresetRead(
        id="custom_http",
        name="自定义 Streamable HTTP",
        description="连接任意支持 MCP Streamable HTTP 协议的远程或本机服务（推荐 Docker 部署使用）。",
        transport="streamable_http",
        url="http://127.0.0.1:8080/mcp",
        headers_template=["Authorization"],
        hint="如 mousehole 运行在 Docker 内且 MCP 服务在宿主机，请将地址改为 http://host.docker.internal:<端口>/mcp。",
    ),
    McpPresetRead(
        id="custom_stdio",
        name="自定义本地命令 (stdio)",
        description="通过本地可执行命令启动标准 stdio MCP Server（仅本机源码运行推荐）。",
        transport="stdio",
        command="uvx",
        args=["your-mcp-server"],
        env_template=[],
        hint="需确保本机已安装对应命令（如 uvx / npx / python）。Docker 精简容器内建议改用 Streamable HTTP。",
    ),
    McpPresetRead(
        id="fetch",
        name="Fetch 网页抓取",
        description="通过官方 mcp-server-fetch 实时抓取公开网页并转为 Markdown。",
        transport="stdio",
        command="uvx",
        args=["mcp-server-fetch"],
        env_template=[],
        hint="添加后点击「测试并发现」，确认只读策略是否需要调整为直通。",
    ),
    McpPresetRead(
        id="sqlite",
        name="SQLite 本地数据库",
        description="连接指定的本地 SQLite 数据库文件，执行受控查询与表结构查看。",
        transport="stdio",
        command="uvx",
        args=["mcp-server-sqlite", "--db-path", "path/to/database.db"],
        env_template=[],
        hint="请将参数中的 path/to/database.db 替换为实际数据库路径，建议将写表/修改工具设为「审批」或「禁用」。",
    ),
    McpPresetRead(
        id="tavily_http",
        name="Tavily / 搜索服务 (HTTP)",
        description="通过 Streamable HTTP 接入联网搜索 MCP 服务，为工作模式补充实时信息。",
        transport="streamable_http",
        url="https://mcp.tavily.com/mcp/",
        headers_template=["Authorization"],
        hint="请填入实际的服务端点与 Bearer Token（例如 Authorization: Bearer tvly-...），密钥仅保存在本机。",
    ),
]


def list_presets() -> list[McpPresetRead]:
    return list(MCP_PRESETS)

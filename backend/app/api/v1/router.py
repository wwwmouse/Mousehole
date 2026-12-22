# 模块职责：/api/v1 路由注册表；新模块只在这里挂载，不在 main.py 散落。

from fastapi import APIRouter

from app.api.v1 import (
    artifacts,
    chat,
    files,
    health,
    mcp,
    models,
    ocr,
    projects,
    providers,
    rag,
    settings,
    skills,
    stats,
    task_files,
    tasks,
    workspaces,
)

api_router = APIRouter()
api_router.include_router(health.router, tags=["health"])
api_router.include_router(providers.router, prefix="/providers", tags=["providers"])
api_router.include_router(settings.router, prefix="/settings", tags=["settings"])
api_router.include_router(models.router, prefix="/models", tags=["models"])
api_router.include_router(mcp.router, prefix="/mcp", tags=["mcp"])
api_router.include_router(chat.router, prefix="/tasks", tags=["chat"])
api_router.include_router(skills.router, tags=["skills"])
api_router.include_router(stats.router, tags=["stats"])
api_router.include_router(artifacts.router, tags=["artifacts"])
api_router.include_router(workspaces.router, prefix="/workspaces", tags=["workspaces"])
api_router.include_router(projects.router, prefix="/projects", tags=["projects"])
api_router.include_router(tasks.router, prefix="/tasks", tags=["tasks"])
api_router.include_router(files.router, prefix="/files", tags=["files"])
api_router.include_router(ocr.router, tags=["ocr"])
api_router.include_router(rag.router, tags=["rag"])
api_router.include_router(task_files.router, prefix="/tasks", tags=["task-files"])

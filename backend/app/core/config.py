# 模块职责：应用配置的唯一入口（pydantic-settings），集中全部环境变量与默认值。
# 对外函数：
# - get_settings()：进程级单例；测试覆盖环境变量后需 clear_settings_cache()。
# 约束：新增配置项必须在这里声明，禁止在业务模块里散落 os.getenv。

from __future__ import annotations

from functools import lru_cache
import os
from pathlib import Path
from urllib.parse import urlsplit

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_DIR.parent
_SECRET_CONFIG_FILENAMES = (
    "provider_config.json",
    "runtime_services.json",
    "mcp_config.json",
)
_LOOPBACK_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})


def _is_posix() -> bool:
    return os.name == "posix"


class Settings(BaseSettings):
    """Application settings, loaded from environment variables and .env files."""

    model_config = SettingsConfigDict(
        env_file=(str(REPO_ROOT / ".env"), str(BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "mousehole"
    api_prefix: str = "/api/v1"
    database_url: str = (
        "postgresql+pg8000://mousehole:mousehole@localhost:5433/mousehole"
    )
    storage_dir: Path = REPO_ROOT / "storage"
    data_dir: Path = REPO_ROOT / "data"
    default_workspace_name: str = "My Workspace"
    max_upload_mb: int = 50
    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

    # 每个 Chat 请求最多携带多少条历史消息（user/assistant 各算一条）。
    chat_history_limit: int = 80
    # Ollama 地址：Docker 模式应指向宿主机（host.docker.internal），
    # 本机直接运行 backend 时用 127.0.0.1。
    ollama_base_url: str = "http://127.0.0.1:11434"
    # --- Phase 5 (H1/H5) runtime knobs -------------------------------------
    # Logging: stdlib level name; sensitive values are filtered by core.logging.
    log_level: str = "INFO"
    # Legacy compatibility knob retained for config-override tests (unused after ADR-0022).
    max_concurrency: int = 2
    # Upper bound for a single file's read+parse job (seconds).
    parse_timeout_seconds: float = 120.0
    # Fallback context budget when Workspace/Task does not override it.
    default_context_budget_tokens: int = 32_768
    # Known model windows, keyed "provider/model"; unknown models use
    # builder.DEFAULT_WINDOW. Override with MODEL_CONTEXT_WINDOWS='{"p/m": 8192}'.
    model_context_windows: dict[str, int] = {
        "deepseek/deepseek-flash": 1_000_000,
        "deepseek/deepseek-v4-pro": 1_000_000,
        "openai/gpt-4o": 128_000,
        "openai/gpt-4o-mini": 128_000,
    }

    # --- Phase 6 OCR（页面准备）--------------------------------------------
    # OCR 参数统一走 Settings：此前散落在 ocr/service.py 的 os.getenv，
    # 会导致 .env、Docker environment、代码默认值三处不一致。
    # 扫描页判定：图片覆盖率 >= 阈值（0–100）即走 VLM OCR。
    ocr_enabled: bool = True
    ocr_vlm_base_url: str = "http://127.0.0.1:11434/v1"
    ocr_vlm_model: str = "qwen3-vl:4b-instruct"
    ocr_vlm_api_key: str = "ollama"
    ocr_vlm_timeout_seconds: float = 180.0
    ocr_vlm_max_tokens: int = 4_096
    ocr_dpi: int = 200
    # 送 VLM 的单页图像像素上限：Ollama 默认上下文较小，过大会把图片 token
    # 挤满导致模型返回空内容；按页面尺寸自动降采样到该上限。
    ocr_vlm_max_pixels: int = 1_500_000
    ocr_image_coverage_threshold: float = 70.0

    # --- Phase 6 RAG -------------------------------------------------------
    # 使用 Ollama 本地 embedding；默认 bge-m3 适合中文资料。
    rag_embedding_base_url: str = "http://127.0.0.1:11434/api"
    rag_embedding_model: str = "bge-m3"
    rag_embedding_timeout_seconds: float = 120.0
    rag_chunk_size: int = 900
    rag_chunk_overlap: int = 120
    # 课程表等表格页可放宽块大小；默认为 900 以保持检索精度，
    # 需要时再显式调大（调大后应重新评测并重建索引）。
    rag_table_chunk_size: int = 900
    rag_recall_top_k: int = 20
    rag_rerank_top_k: int = 12
    # RRF 平滑常数；60 是常用经验值，调大更依赖多榜单共识，调小更偏向头部。
    rag_rrf_k: int = 60
    rag_context_budget_tokens: int = 8_000
    # 命中表格/课程页时，把相邻页一起放进上下文，弥补单页分片。
    rag_page_window: int = 2
    rag_neighbor_max_chunks: int = 12
    # 只有索引块达到该数量才优先走 RAG；小文档继续全文。
    rag_min_chunks: int = 20

    # --- 知识库：结构化分块 ------------------------------------------------
    # 目标块大小（字符）；超长的普通段落才进入递归兜底。
    rag_chunk_target_chars: int = 800
    rag_chunk_min_chars: int = 200
    # 表格/代码/公式等原子块的硬上限：超过后按行切分，公式不切。
    rag_atomic_hard_cap_chars: int = 4_000
    # PDF 表格页（启发式识别，本质是文本行）按行切分的目标大小；
    # 真实 Markdown 表格仍保持原子，直到 hard_cap。
    rag_table_page_chunk_chars: int = 900
    # 递归兜底到字符级时的重叠字符数（结构层不重叠）。
    rag_chunk_fallback_overlap: int = 80

    # --- 知识库：任务队列 ------------------------------------------------
    # 并行 worker 数（PostgreSQL 用 FOR UPDATE SKIP LOCKED 领取任务）。
    rag_worker_count: int = 2
    rag_worker_poll_seconds: float = 1.0
    # 心跳超过该秒数未更新，视为 worker 失联，任务可回收重试。
    # 必须大于单页 VLM OCR 超时（默认 180s）与单批 Embedding 超时（默认 120s）。
    rag_job_stale_seconds: float = 300.0
    rag_job_max_attempts: int = 3
    rag_job_retry_backoff_seconds: int = 30

    # --- Office 接入上限（Word/Excel → Markdown）------------------------
    office_max_rows_per_sheet: int = 2_000
    office_max_cols_per_sheet: int = 50

    # --- Phase 10 MCP Client（外部工具连接与审批）------------------------
    mcp_tool_timeout_seconds: float = 30.0
    mcp_connect_timeout_seconds: float = 15.0
    mcp_approval_timeout_seconds: float = 180.0
    mcp_tool_result_max_chars: int = 16_000
    mcp_max_active_tools: int = 40

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    def ensure_directories(self) -> None:
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.tighten_secret_permissions()

    def tighten_secret_permissions(self) -> None:
        """Ensure existing credential config files are 0600 on POSIX platforms."""
        if not _is_posix():
            return
        for filename in _SECRET_CONFIG_FILENAMES:
            candidate = self.data_dir / filename
            if candidate.is_file():
                try:
                    os.chmod(candidate, 0o600)
                except OSError:
                    pass

    def non_loopback_exposure_warnings(
        self, *, bind_host: str | None = None
    ) -> list[str]:
        """Detect non-loopback bind host or CORS origins on an unauthenticated workspace."""
        warnings: list[str] = []
        raw_host = (
            bind_host
            if bind_host is not None
            else (os.environ.get("UVICORN_HOST") or os.environ.get("HOST") or "")
        ).strip().lower()
        if raw_host and raw_host not in _LOOPBACK_HOSTS:
            warnings.append(
                f"检测到服务绑定地址为非回环地址 ({raw_host})：mousehole 当前为单用户无鉴权本地工作台，"
                "暴露到局域网/公网将导致任何可达客户端读写全部资料与连接器。"
            )
        exposed_origins: list[str] = []
        for origin in self.cors_origins:
            cleaned = str(origin).strip()
            if not cleaned:
                continue
            if cleaned == "*":
                exposed_origins.append(cleaned)
                continue
            host = (urlsplit(cleaned).hostname or "").strip().lower()
            if host and host not in _LOOPBACK_HOSTS:
                exposed_origins.append(cleaned)
        if exposed_origins:
            warnings.append(
                f"检测到 CORS_ORIGINS 含非本机来源 ({', '.join(exposed_origins)})："
                "当前版本无登录鉴权，请仅在本机回环地址使用或置于带强认证的网关之后。"
            )
        return warnings


@lru_cache
def get_settings() -> Settings:
    """Return cached runtime settings without filesystem side effects.

    Directory creation happens explicitly in application lifespan startup
    (`Settings.ensure_directories`) or lazily when storage/config files write.
    """
    return Settings()


def clear_settings_cache() -> None:
    """Tests use this after overriding environment variables."""
    get_settings.cache_clear()

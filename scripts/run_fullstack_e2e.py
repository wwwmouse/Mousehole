"""在隔离临时目录中启动真实后端 + Fake OpenAI + vite preview 并运行全栈 Playwright E2E。

退出时（无论成败）强制清理全部子进程与临时目录，绝不污染工作区 data/ 或 storage/。
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT / "backend"
FRONTEND_DIR = ROOT / "frontend"

FAKE_PORT = 18089
BACKEND_PORT = 18000
FRONTEND_PORT = 18090


def _wait_http(url: str, timeout: float = 30.0) -> None:
    deadline = time.monotonic() + timeout
    last_err: Exception | None = None
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2.0) as resp:
                if resp.status < 500:
                    return
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_err = exc
        time.sleep(0.35)
    raise RuntimeError(f"等待服务就绪超时：{url}（{last_err}）")


def _terminate(proc: subprocess.Popen[str] | subprocess.Popen[bytes] | None) -> None:
    if proc is None or proc.poll() is not None:
        return
    try:
        proc.terminate()
        proc.wait(timeout=5)
    except (subprocess.TimeoutExpired, OSError):
        try:
            proc.kill()
            proc.wait(timeout=3)
        except OSError:
            pass


def main() -> int:
    temp_root = Path(tempfile.mkdtemp(prefix="mousehole-fullstack-e2e-"))
    data_dir = temp_root / "data"
    storage_dir = temp_root / "storage"
    data_dir.mkdir(parents=True, exist_ok=True)
    storage_dir.mkdir(parents=True, exist_ok=True)
    db_path = (temp_root / "e2e.db").as_posix()

    # 配置指向本地 Fake OpenAI 桩（零外网依赖、零费用）
    (data_dir / "provider_config.json").write_text(
        json.dumps(
            {
                "default_model": {"provider": "openai", "model": "fake-gpt-e2e"},
                "providers": {
                    "openai": {
                        "api_key": "sk-fake-e2e-key",
                        "base_url": f"http://127.0.0.1:{FAKE_PORT}/v1",
                        "models": ["fake-gpt-e2e"],
                        "default_model": "fake-gpt-e2e",
                    }
                },
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    (data_dir / "runtime_services.json").write_text(
        json.dumps(
            {
                "embedding": {
                    "protocol": "openai",
                    "base_url": f"http://127.0.0.1:{FAKE_PORT}/v1",
                    "model": "fake-embed-e2e",
                    "api_key": "sk-fake-e2e-key",
                    "timeout_seconds": 15.0,
                },
                "ocr": {
                    "enabled": False,
                    "base_url": f"http://127.0.0.1:{FAKE_PORT}/v1",
                    "model": "fake-ocr",
                    "api_key": "sk-fake-e2e-key",
                    "timeout_seconds": 15.0,
                    "max_tokens": 1024,
                },
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    backend_env = os.environ.copy()
    backend_env.update(
        {
            "DATABASE_URL": f"sqlite:///{db_path}",
            "DATA_DIR": str(data_dir),
            "STORAGE_DIR": str(storage_dir),
            "CORS_ORIGINS": json.dumps(
                [f"http://127.0.0.1:{FRONTEND_PORT}", f"http://localhost:{FRONTEND_PORT}"]
            ),
            "RAG_EMBEDDING_MODEL": "fake-embed-e2e",
            "OCR_ENABLED": "false",
        }
    )

    pw_tmp = temp_root / "pw-tmp"
    pw_tmp.mkdir(parents=True, exist_ok=True)
    frontend_env = os.environ.copy()
    frontend_env.update(
        {
            "VITE_API_PROXY": f"http://127.0.0.1:{BACKEND_PORT}",
            "PLAYWRIGHT_BASE_URL": f"http://127.0.0.1:{FRONTEND_PORT}",
            "FULLSTACK_E2E": "1",
            "TMP": str(pw_tmp),
            "TEMP": str(pw_tmp),
            "TMPDIR": str(pw_tmp),
        }
    )

    fake_proc: subprocess.Popen[bytes] | None = None
    backend_proc: subprocess.Popen[bytes] | None = None
    frontend_proc: subprocess.Popen[bytes] | None = None

    try:
        print("[fullstack-e2e] 1/5 初始化隔离临时 SQLite 数据库…", flush=True)
        init_script = (
            "from app.infrastructure.database.base import Base; "
            "from app.infrastructure.database import models; "
            "from app.infrastructure.database.session import get_engine; "
            "Base.metadata.create_all(bind=get_engine())"
        )
        subprocess.run(
            [sys.executable, "-c", init_script],
            cwd=str(BACKEND_DIR),
            env=backend_env,
            check=True,
        )

        print("[fullstack-e2e] 2/5 启动 Fake OpenAI 桩…", flush=True)
        fake_proc = subprocess.Popen(
            [
                sys.executable,
                str(ROOT / "scripts" / "fake_openai_server.py"),
                "--host",
                "127.0.0.1",
                "--port",
                str(FAKE_PORT),
            ],
            cwd=str(ROOT),
        )
        _wait_http(f"http://127.0.0.1:{FAKE_PORT}/health")

        print("[fullstack-e2e] 3/5 启动真实 FastAPI 后端…", flush=True)
        backend_proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "app.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(BACKEND_PORT),
            ],
            cwd=str(BACKEND_DIR),
            env=backend_env,
        )
        _wait_http(f"http://127.0.0.1:{BACKEND_PORT}/api/v1/health")

        print("[fullstack-e2e] 4/5 启动前端 vite preview（真实 /api 反向代理）…", flush=True)
        npm_bin = "npm.cmd" if os.name == "nt" else "npm"
        frontend_proc = subprocess.Popen(
            [
                npm_bin,
                "run",
                "preview",
                "--",
                "--host",
                "127.0.0.1",
                "--port",
                str(FRONTEND_PORT),
            ],
            cwd=str(FRONTEND_DIR),
            env=frontend_env,
        )
        _wait_http(f"http://127.0.0.1:{FRONTEND_PORT}/")

        print("[fullstack-e2e] 5/5 运行 Playwright 全栈冒烟测试…", flush=True)
        npx_bin = "npx.cmd" if os.name == "nt" else "npx"
        result = subprocess.run(
            [npx_bin, "playwright", "test", "e2e/fullstack-smoke.spec.ts"],
            cwd=str(FRONTEND_DIR),
            env=frontend_env,
        )
        return result.returncode
    finally:
        _terminate(frontend_proc)
        _terminate(backend_proc)
        _terminate(fake_proc)
        shutil.rmtree(temp_root, ignore_errors=True)
        print(f"[fullstack-e2e] 已清理临时目录：{temp_root}", flush=True)


if __name__ == "__main__":
    raise SystemExit(main())

"""静态导出 FastAPI OpenAPI Schema 到前端仓库，或校验两者是否一致（无需 DB/网络）。"""

from __future__ import annotations

import argparse
import difflib
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT / "backend"
DEFAULT_OUTPUT = ROOT / "frontend" / "src" / "api" / "openapi.json"


def _normalize_schema(node: Any) -> Any:
    """消除 FastAPI 0.165.x 与 0.168.x+ 在 UploadFile OpenAPI 3.1 表示上的小差异。"""
    if isinstance(node, dict):
        normalized = {key: _normalize_schema(value) for key, value in node.items()}
        if (
            normalized.get("type") == "string"
            and normalized.get("contentMediaType") == "application/octet-stream"
        ):
            normalized.setdefault("format", "binary")
        return normalized
    if isinstance(node, list):
        return [_normalize_schema(item) for item in node]
    return node


def _build_schema_text() -> str:
    if str(BACKEND_DIR) not in sys.path:
        sys.path.insert(0, str(BACKEND_DIR))
    from app.main import app

    schema = _normalize_schema(app.openapi())
    return json.dumps(schema, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="导出或校验 FastAPI OpenAPI Schema")
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help=f"输出路径（默认：{DEFAULT_OUTPUT}）",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="仅校验磁盘文件是否与当前 app.openapi() 一致",
    )
    args = parser.parse_args()
    output_path: Path = args.output
    expected = _build_schema_text()

    if args.check:
        if not output_path.is_file():
            print(
                f"缺少 OpenAPI 文件：{output_path}，请先运行 python scripts/export_openapi.py",
                file=sys.stderr,
            )
            return 1
        actual = output_path.read_text(encoding="utf-8").replace("\r\n", "\n")
        if actual != expected:
            diff_lines = list(
                difflib.unified_diff(
                    actual.splitlines(),
                    expected.splitlines(),
                    fromfile=str(output_path),
                    tofile="current app.openapi()",
                    n=2,
                )
            )
            print(
                f"OpenAPI Schema 已漂移：{output_path}\n"
                "请运行 python scripts/export_openapi.py 与前端 npm run api:gen 同步契约。",
                file=sys.stderr,
            )
            for line in diff_lines[:60]:
                print(line, file=sys.stderr)
            return 1
        print(f"OK: OpenAPI Schema 一致 ({output_path})")
        return 0

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(expected, encoding="utf-8", newline="\n")
    print(f"OK: 已导出 OpenAPI Schema 至 {output_path} ({len(expected)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

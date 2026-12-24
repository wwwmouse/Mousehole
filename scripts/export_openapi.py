"""静态导出 FastAPI OpenAPI Schema 到前端仓库，或校验两者是否一致（无需 DB/网络）。"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT / "backend"
DEFAULT_OUTPUT = ROOT / "frontend" / "src" / "api" / "openapi.json"


def _build_schema_text() -> str:
    if str(BACKEND_DIR) not in sys.path:
        sys.path.insert(0, str(BACKEND_DIR))
    from app.main import app

    schema = app.openapi()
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
            print(f"缺少 OpenAPI 文件：{output_path}，请先运行 python scripts/export_openapi.py", file=sys.stderr)
            return 1
        actual = output_path.read_text(encoding="utf-8").replace("\r\n", "\n")
        if actual != expected:
            print(
                f"OpenAPI Schema 已漂移：{output_path}\n"
                "请运行 python scripts/export_openapi.py 与前端 npm run api:gen 同步契约。",
                file=sys.stderr,
            )
            return 1
        print(f"OK: OpenAPI Schema 一致 ({output_path})")
        return 0

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(expected, encoding="utf-8", newline="\n")
    print(f"OK: 已导出 OpenAPI Schema 至 {output_path} ({len(expected)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""校验根级 VERSION、后端兜底常量与前端 package/lockfile 版本号是否一致。"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    version_file = ROOT / "VERSION"
    if not version_file.is_file():
        print("缺少根级 VERSION 文件", file=sys.stderr)
        return 1
    expected = version_file.read_text(encoding="utf-8").strip()
    if not expected:
        print("根级 VERSION 文件为空", file=sys.stderr)
        return 1

    errors: list[str] = []

    py_version = ROOT / "backend" / "app" / "core" / "version.py"
    py_text = py_version.read_text(encoding="utf-8")
    match = re.search(r'^FALLBACK_VERSION\s*=\s*"([^"]+)"', py_text, re.MULTILINE)
    if not match or match.group(1) != expected:
        found = match.group(1) if match else "<missing>"
        errors.append(f"backend/app/core/version.py FALLBACK_VERSION={found!r} != {expected!r}")

    pkg_json = json.loads((ROOT / "frontend" / "package.json").read_text(encoding="utf-8"))
    if pkg_json.get("version") != expected:
        errors.append(f"frontend/package.json version={pkg_json.get('version')!r} != {expected!r}")

    lock_json = json.loads((ROOT / "frontend" / "package-lock.json").read_text(encoding="utf-8"))
    if lock_json.get("version") != expected:
        errors.append(
            f"frontend/package-lock.json version={lock_json.get('version')!r} != {expected!r}"
        )
    root_pkg = (lock_json.get("packages") or {}).get("") or {}
    if root_pkg.get("version") != expected:
        errors.append(
            f"frontend/package-lock.json packages[''].version={root_pkg.get('version')!r} != {expected!r}"
        )

    if errors:
        print("版本号不一致：", file=sys.stderr)
        for item in errors:
            print(f"  - {item}", file=sys.stderr)
        return 1

    print(f"OK: 版本号一致 ({expected})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

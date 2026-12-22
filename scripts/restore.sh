#!/usr/bin/env bash
# Restore PostgreSQL + storage/ + data/ from a backup folder (Linux/macOS).
set -euo pipefail

if [[ $# -lt 1 ]]; then
  echo "用法：$0 <backup-dir>" >&2
  exit 1
fi

SRC="$1"
COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.yml}"

if [[ ! -f "${SRC}/mousehole.dump" ]]; then
  echo "缺少 ${SRC}/mousehole.dump" >&2
  exit 1
fi

echo "[1/3] 恢复 PostgreSQL..."
docker compose -f "${COMPOSE_FILE}" exec -T postgres pg_restore -U mousehole -d mousehole --clean --if-exists < "${SRC}/mousehole.dump"

echo "[2/3] 恢复 storage/ 与 data/..."
if [[ -d "${SRC}/storage" ]]; then
  rm -rf storage
  cp -a "${SRC}/storage" storage
fi
if [[ -d "${SRC}/data" ]]; then
  rm -rf data
  cp -a "${SRC}/data" data
  chmod 600 data/provider_config.json data/runtime_services.json 2>/dev/null || true
fi

echo "[3/3] 恢复完成，请重启 backend 服务以刷新连接与缓存。"

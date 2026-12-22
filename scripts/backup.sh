#!/usr/bin/env bash
# Backup PostgreSQL + storage/ + data/ into a timestamped folder (Linux/macOS).
set -euo pipefail

DEST="${1:-./backups}"
COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.yml}"
TIMESTAMP="$(date +%Y%m%d-%H%M%S)"
TARGET="${DEST}/mousehole-${TIMESTAMP}"

mkdir -p "${TARGET}"

echo "[1/3] 导出 PostgreSQL..."
docker compose -f "${COMPOSE_FILE}" exec -T postgres pg_dump -U mousehole -d mousehole -F c > "${TARGET}/mousehole.dump"

echo "[2/3] 复制 storage/ 与 data/..."
if [[ -d storage ]]; then
  cp -a storage "${TARGET}/storage"
fi
if [[ -d data ]]; then
  cp -a data "${TARGET}/data"
fi

echo "[3/3] 完成：${TARGET}"
echo "提示：data/ 中可能包含本地 API Key（provider_config.json / runtime_services.json），请妥善保管备份。"

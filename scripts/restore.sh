#!/usr/bin/env bash
# Restore PostgreSQL + storage/ from a backup folder (Linux/macOS).
# Compatible with unified database.sql + storage.tar.gz backups (Windows & Linux)
# as well as legacy mousehole.dump backups.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="${MOUSEHOLE_REPO_ROOT:-$(cd "${SCRIPT_DIR}/.." && pwd)}"

FORCE=0
SRC=""
for arg in "$@"; do
  case "${arg}" in
    -f|--force)
      FORCE=1
      ;;
    *)
      if [[ -z "${SRC}" ]]; then
        SRC="${arg}"
      else
        echo "用法：$0 <backup-dir> [--force]" >&2
        exit 1
      fi
      ;;
  esac
done

if [[ -z "${SRC}" ]]; then
  echo "用法：$0 <backup-dir> [--force]" >&2
  exit 1
fi

_read_dotenv_value() {
  local key="$1"
  local env_file="${REPO_ROOT}/.env"
  [[ -f "${env_file}" ]] || return 0
  local line
  line="$(grep -E "^[[:space:]]*${key}=" "${env_file}" | tail -n 1 || true)"
  [[ -n "${line}" ]] || return 0
  local val="${line#*=}"
  val="${val%$'\r'}"
  val="${val#\"}"
  val="${val%\"}"
  val="${val#\'}"
  val="${val%\'}"
  printf '%s' "${val}"
}

COMPOSE_FILE="${COMPOSE_FILE:-${REPO_ROOT}/docker-compose.yml}"
DOTENV_PG_USER="$(_read_dotenv_value POSTGRES_USER)"
DOTENV_PG_DB="$(_read_dotenv_value POSTGRES_DB)"
PG_USER="${POSTGRES_USER:-${DOTENV_PG_USER:-mousehole}}"
PG_DB="${POSTGRES_DB:-${DOTENV_PG_DB:-mousehole}}"

SQL_DUMP="${SRC}/database.sql"
LEGACY_DUMP="${SRC}/mousehole.dump"
if [[ ! -f "${SQL_DUMP}" && ! -f "${LEGACY_DUMP}" ]]; then
  echo "缺少备份数据库文件（${SQL_DUMP}）" >&2
  exit 1
fi

if [[ "${FORCE}" -ne 1 ]]; then
  echo "Warning: Restore overwrites the current database and storage files."
  read -r -p "Type YES to continue: " answer
  if [[ "${answer}" != "YES" ]]; then
    echo "Cancelled."
    exit 0
  fi
fi

docker compose -f "${COMPOSE_FILE}" stop backend frontend >/dev/null 2>&1 || true
docker compose -f "${COMPOSE_FILE}" up -d postgres >/dev/null

echo "[1/3] 恢复 PostgreSQL..."
if [[ -f "${SQL_DUMP}" ]]; then
  docker compose -f "${COMPOSE_FILE}" exec -T postgres \
    psql -U "${PG_USER}" -d "${PG_DB}" -v ON_ERROR_STOP=1 \
    -c "DROP SCHEMA public CASCADE; CREATE SCHEMA public;" >/dev/null
  docker compose -f "${COMPOSE_FILE}" exec -T postgres \
    psql -U "${PG_USER}" -d "${PG_DB}" -v ON_ERROR_STOP=1 < "${SQL_DUMP}" >/dev/null
else
  docker compose -f "${COMPOSE_FILE}" exec -T postgres \
    pg_restore -U "${PG_USER}" -d "${PG_DB}" --clean --if-exists < "${LEGACY_DUMP}"
fi

echo "[2/3] 恢复 storage/..."
if [[ -f "${SRC}/storage.tar.gz" ]]; then
  rm -rf "${REPO_ROOT}/storage"
  tar -xzf "${SRC}/storage.tar.gz" -C "${REPO_ROOT}"
elif [[ -d "${SRC}/storage" ]]; then
  rm -rf "${REPO_ROOT}/storage"
  cp -a "${SRC}/storage" "${REPO_ROOT}/storage"
fi

# Legacy backups created before secret exclusion may include data/; tighten permissions if restored.
if [[ -d "${SRC}/data" ]]; then
  rm -rf "${REPO_ROOT}/data"
  cp -a "${SRC}/data" "${REPO_ROOT}/data"
  chmod 600 \
    "${REPO_ROOT}/data/provider_config.json" \
    "${REPO_ROOT}/data/runtime_services.json" \
    "${REPO_ROOT}/data/mcp_config.json" 2>/dev/null || true
fi

docker compose -f "${COMPOSE_FILE}" up -d >/dev/null
docker compose -f "${COMPOSE_FILE}" exec -T postgres \
  psql -U "${PG_USER}" -d "${PG_DB}" -t -A -c "SELECT 'tasks=' || count(*) FROM tasks;"

echo "[3/3] Restore complete. Re-enter provider / MCP credentials in Settings if needed."

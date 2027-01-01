#!/usr/bin/env bash
# Backup PostgreSQL (database.sql) + storage/ (storage.tar.gz) + manifest.json (Linux/macOS).
# Secrets in data/ (provider_config.json / runtime_services.json / mcp_config.json) are excluded by default.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="${MOUSEHOLE_REPO_ROOT:-$(cd "${SCRIPT_DIR}/.." && pwd)}"

# Read POSTGRES_USER / POSTGRES_DB from .env safely (without executing arbitrary shell code)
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

OUTPUT_ROOT="${1:-${REPO_ROOT}/backups}"
COMPOSE_FILE="${COMPOSE_FILE:-${REPO_ROOT}/docker-compose.yml}"
STORAGE_DIR="${STORAGE_DIR_NAME:-storage}"
DOTENV_PG_USER="$(_read_dotenv_value POSTGRES_USER)"
DOTENV_PG_DB="$(_read_dotenv_value POSTGRES_DB)"
PG_USER="${POSTGRES_USER:-${DOTENV_PG_USER:-mousehole}}"
PG_DB="${POSTGRES_DB:-${DOTENV_PG_DB:-mousehole}}"

TIMESTAMP="$(date +%Y%m%d-%H%M%S)"
TARGET="${OUTPUT_ROOT}/${TIMESTAMP}"
mkdir -p "${TARGET}"

echo "mousehole backup -> ${TARGET}"

if ! docker compose -f "${COMPOSE_FILE}" ps --status running postgres >/dev/null 2>&1; then
  echo "docker compose postgres is not running." >&2
  exit 1
fi

DUMP_PATH="${TARGET}/database.sql"
echo "[1/3] 导出 PostgreSQL..."
docker compose -f "${COMPOSE_FILE}" exec -T postgres \
  pg_dump -U "${PG_USER}" -d "${PG_DB}" --no-owner --no-privileges > "${DUMP_PATH}"

if [[ ! -s "${DUMP_PATH}" ]] || ! grep -q "PostgreSQL database dump" "${DUMP_PATH}"; then
  echo "Database backup validation failed: ${DUMP_PATH}" >&2
  exit 1
fi

STORAGE_PATH="${REPO_ROOT}/${STORAGE_DIR}"
STORAGE_ARCHIVE="${TARGET}/storage.tar.gz"
STORAGE_FIELD="null"
echo "[2/3] 归档 storage/..."
if [[ -d "${STORAGE_PATH}" ]]; then
  tar -czf "${STORAGE_ARCHIVE}" -C "${REPO_ROOT}" "${STORAGE_DIR}"
  STORAGE_FIELD='"storage.tar.gz"'
else
  echo "Warning: Storage directory not found: ${STORAGE_PATH}" >&2
fi

CREATED_AT="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
cat > "${TARGET}/manifest.json" <<EOF
{
  "created_at": "${CREATED_AT}",
  "database": "database.sql",
  "storage": ${STORAGE_FIELD},
  "pg_user": "${PG_USER}",
  "pg_database": "${PG_DB}",
  "secrets_included": false
}
EOF

echo "[3/3] Backup complete: database.sql, manifest.json"
if [[ -f "${STORAGE_ARCHIVE}" ]]; then
  echo "Storage archive: storage.tar.gz"
fi
echo "Secrets are NOT included (data/ excluded). Re-enter provider / MCP credentials after restore."

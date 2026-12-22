#!/usr/bin/env bash
set -euo pipefail
if [[ $# -ne 1 ]]; then echo "Usage: ./scripts/restore.sh backups/nwo-noc-YYYYMMDD-HHMMSS.sql.gz"; exit 1; fi
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd); cd "$ROOT"
FILE="$1"; [[ -f "$FILE" ]] || { echo "Backup not found: $FILE"; exit 1; }; gzip -t "$FILE"
read_env(){ local key="$1"; local value; value=$(grep -E "^${key}=" .env | tail -1 | cut -d= -f2- || true); value="${value%\"}"; value="${value#\"}"; printf '%s' "$value"; }
POSTGRES_USER=$(read_env POSTGRES_USER); POSTGRES_DB=$(read_env POSTGRES_DB)
[[ $POSTGRES_DB =~ ^restore_[a-z0-9_]+$ ]] || { echo 'Legacy SQL restore requires an isolated restore_* target; source/live databases and encrypted host packages are forbidden. See BACKUP_RESTORE.md.' >&2; exit 2; }
[[ ${FORCE_RESTORE:-} != YES ]] || { echo 'FORCE_RESTORE is unsupported; existing data must never be overwritten.' >&2; exit 2; }
TABLES=$(docker compose exec -T db psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Atc "select count(*) from pg_tables where schemaname='public'" | tr -d '[:space:]')
[[ $TABLES =~ ^[0-9]+$ ]] || { echo 'Target database emptiness was not verified; restore stopped.' >&2; exit 2; }
if [[ "${TABLES:-0}" != "0" ]]; then
  echo "Refusing to restore into a non-empty database ($TABLES public tables)."
  echo "Preserve existing data and volumes. Prepare a separately authorized isolated recovery target; see BACKUP_RESTORE.md."
  exit 2
fi
gunzip -c "$FILE" | docker compose exec -T db psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"
echo "Restore completed from $FILE"

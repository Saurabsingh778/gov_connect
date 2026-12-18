#!/usr/bin/env bash
# Automated PostgreSQL backup with gzip compression and 7-day retention rotation.
# Usage: ./infra/scripts/backup_postgres.sh [container_name]
# Restore: gunzip -c backups/govconnect_YYYYMMDD_HHMMSS.sql.gz | docker exec -i govconnect-postgres psql -U govconnect -d govconnect

set -euo pipefail

CONTAINER="${1:-govconnect-postgres}"
DB_USER="${POSTGRES_USER:-govconnect}"
DB_NAME="${POSTGRES_DB:-govconnect}"
BACKUP_DIR="${BACKUP_DIR:-backups}"
RETENTION_DAYS="${RETENTION_DAYS:-7}"

mkdir -p "$BACKUP_DIR"
STAMP="$(date -u +%Y%m%d_%H%M%S)"
OUT_FILE="${BACKUP_DIR}/${DB_NAME}_${STAMP}.sql.gz"

echo "[backup] Dumping database '${DB_NAME}' from container '${CONTAINER}' -> ${OUT_FILE}"
docker exec "$CONTAINER" pg_dump -U "$DB_USER" -d "$DB_NAME" --no-owner --no-acl | gzip -9 > "$OUT_FILE"

SIZE="$(du -h "$OUT_FILE" | cut -f1)"
echo "[backup] Completed (${SIZE}). Pruning backups older than ${RETENTION_DAYS} days..."
find "$BACKUP_DIR" -name "${DB_NAME}_*.sql.gz" -type f -mtime +"$RETENTION_DAYS" -delete
echo "[backup] Done."

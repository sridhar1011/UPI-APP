#!/usr/bin/env bash
set -euo pipefail

BACKUP_DIR="${BACKUP_DIR:-./backups}"
RETENTION_DAYS="${RETENTION_DAYS:-14}"
CONTAINER_NAME="${DB_CONTAINER:-upi_payment_platform-db-1}"
DB_NAME="${POSTGRES_DB:-upipay}"
DB_USER="${POSTGRES_USER:-upipay}"

mkdir -p "$BACKUP_DIR"
TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
OUT_FILE="${BACKUP_DIR}/upipay_${TIMESTAMP}.dump"

echo "Creating compressed PostgreSQL custom-format backup: ${OUT_FILE}"
docker exec -t "$CONTAINER_NAME" pg_dump -U "$DB_USER" -d "$DB_NAME" -Fc > "$OUT_FILE"

if [ ! -s "$OUT_FILE" ]; then
  echo "ERROR: Backup file is empty!" >&2
  exit 1
fi

echo "Pruning backups older than ${RETENTION_DAYS} days..."
find "$BACKUP_DIR" -type f -name "upipay_*.dump" -mtime "+${RETENTION_DAYS}" -delete
echo "Backup completed successfully: ${OUT_FILE}"

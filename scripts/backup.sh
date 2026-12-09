#!/usr/bin/env bash
# Nightly backup: PostGIS dump + drone data mirror.
# Schedule with cron, e.g.:  0 3 * * *  /path/to/scripts/backup.sh
set -euo pipefail

REPO_DIR="$(cd "$(dirname "$0")/.." && pwd)"
set -a; source "$REPO_DIR/.env"; set +a

STAMP="$(date +%F)"
mkdir -p "$BACKUP_DIR/postgis" "$BACKUP_DIR/drone"

# 1. PostGIS dump (custom format, restore with pg_restore)
docker exec postgis pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc \
  > "$BACKUP_DIR/postgis/${POSTGRES_DB}_${STAMP}.dump"

# Keep 14 days of dumps
find "$BACKUP_DIR/postgis" -name "*.dump" -mtime +14 -delete

# 2. Mirror raw drone data (processed outputs can be regenerated)
rsync -a --delete "$DRONE_DIR/incoming/" "$BACKUP_DIR/drone/incoming/"

# 3. Off-site: encrypted copy to Google Drive via rclone "crypt" remote.
#    Files are encrypted on this machine before upload; Drive only sees ciphertext.
#    Skipped if RCLONE_REMOTE is unset or rclone isn't installed.
if [[ -n "${RCLONE_REMOTE:-}" ]] && command -v rclone >/dev/null; then
  rclone sync "$BACKUP_DIR/postgis"        "$RCLONE_REMOTE/postgis"        --transfers 4 --log-level NOTICE
  rclone sync "$DRONE_DIR/incoming"        "$RCLONE_REMOTE/drone/incoming" --transfers 4 --log-level NOTICE
  echo "Off-site sync complete"
fi

echo "Backup complete: $STAMP"

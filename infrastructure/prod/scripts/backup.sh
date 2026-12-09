#!/usr/bin/env bash
# Back up the app database and the run data. Run from anywhere on the VM, as root (or a docker user):
#   bash scripts/backup.sh
# Writes BACKUP_DIR/<UTC time>/ with dbtui.dump (pg_dump, custom format), data.tar.gz (/var/lib/dbtui/data:
# logs, artifacts, ssh known_hosts) and SHA256SUMS, then deletes backups older than BACKUP_KEEP_DAYS.
# Not included, on purpose: .env (DBTUI_SECRET_KEY: keep it in a secret manager), Studio working copies
# (their commits are pushed) and per-run checkouts (deleted after each run). Copy BACKUP_DIR off the VM.
set -euo pipefail
cd "$(dirname "$0")/.."
[ -f .env ] || { echo "Missing .env (run from infrastructure/prod on the VM)"; exit 1; }
# Only the backup settings are read from .env.
BACKUP_DIR="${BACKUP_DIR:-$(grep -E '^BACKUP_DIR=' .env | cut -d= -f2- || true)}"
BACKUP_DIR="${BACKUP_DIR:-/var/backups/dbtui}"
KEEP_DAYS="${BACKUP_KEEP_DAYS:-$(grep -E '^BACKUP_KEEP_DAYS=' .env | cut -d= -f2- || true)}"
KEEP_DAYS="${KEEP_DAYS:-14}"
DBTUI_ROOT="${DBTUI_ROOT:-/var/lib/dbtui}"

stamp="$(date -u +%Y%m%dT%H%M%SZ)"
target="$BACKUP_DIR/$stamp"
umask 077  # backups hold encrypted secrets and run logs: owner only
mkdir -p "$target"

echo "Backing up the database..."
docker compose --env-file .env exec -T postgres pg_dump -U dbtui -d dbtui --format=custom > "$target/dbtui.dump.part"
mv "$target/dbtui.dump.part" "$target/dbtui.dump"

if [ -d "$DBTUI_ROOT/data" ]; then
  echo "Backing up $DBTUI_ROOT/data..."
  tar -C "$DBTUI_ROOT" -czf "$target/data.tar.gz" data
fi

(cd "$target" && sha256sum -- * > SHA256SUMS)
echo "Backup written to $target ($(du -sh "$target" | cut -f1))"

if [ "$KEEP_DAYS" -gt 0 ]; then
  find "$BACKUP_DIR" -mindepth 1 -maxdepth 1 -type d -name '20*Z' -mtime +"$KEEP_DAYS" -print -exec rm -rf {} +
fi

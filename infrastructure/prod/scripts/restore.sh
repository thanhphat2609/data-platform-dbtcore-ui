#!/usr/bin/env bash
# Restore a backup made by backup.sh. Stops the API, replaces the app database and the run data, starts it again.
#   bash scripts/restore.sh /var/backups/dbtui/20261209T020000Z [--yes]
# The .env must hold the same DBTUI_SECRET_KEY as when the backup was made, or stored secrets cannot be read.
set -euo pipefail
cd "$(dirname "$0")/.."
src="${1:?usage: restore.sh BACKUP_FOLDER [--yes]}"
DBTUI_ROOT="${DBTUI_ROOT:-/var/lib/dbtui}"
[ -f "$src/dbtui.dump" ] || { echo "No dbtui.dump in $src"; exit 1; }
[ -f .env ] || { echo "Missing .env (run from infrastructure/prod on the VM)"; exit 1; }
(cd "$src" && sha256sum --check --quiet SHA256SUMS) || { echo "Checksums do not match: not restoring"; exit 1; }

if [ "${2:-}" != "--yes" ]; then
  read -r -p "Replace the app database and $DBTUI_ROOT/data with $src? Type yes: " answer
  [ "$answer" = "yes" ] || { echo "Nothing changed."; exit 1; }
fi

compose=(docker compose --env-file .env)
"${compose[@]}" stop api
echo "Restoring the database..."
"${compose[@]}" up -d postgres
until "${compose[@]}" exec -T postgres pg_isready -U dbtui -q; do sleep 1; done
"${compose[@]}" exec -T postgres pg_restore -U dbtui -d dbtui --clean --if-exists --no-owner < "$src/dbtui.dump"

if [ -f "$src/data.tar.gz" ]; then
  echo "Restoring $DBTUI_ROOT/data..."
  rm -rf "$DBTUI_ROOT/data.restore-old"
  [ -d "$DBTUI_ROOT/data" ] && mv "$DBTUI_ROOT/data" "$DBTUI_ROOT/data.restore-old"
  tar -C "$DBTUI_ROOT" -xzf "$src/data.tar.gz"
  rm -rf "$DBTUI_ROOT/data.restore-old"
fi

"${compose[@]}" up -d api
echo "Restored from $src. Runs that were in progress when the backup was made show as failed."

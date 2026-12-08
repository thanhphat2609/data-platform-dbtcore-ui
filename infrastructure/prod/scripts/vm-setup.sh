#!/usr/bin/env bash
# One-time setup for a fresh Ubuntu/Debian VM. Run as root.
set -euo pipefail
apt-get update && apt-get install -y ca-certificates curl ufw
curl -fsSL https://get.docker.com | sh
mkdir -p /var/lib/dbtui/workspaces /var/lib/dbtui/data
ufw allow 22/tcp && ufw allow 80/tcp && ufw allow 443/tcp && ufw --force enable
echo "Done. Copy infrastructure/prod to the VM, create .env, then run scripts/deploy.sh"

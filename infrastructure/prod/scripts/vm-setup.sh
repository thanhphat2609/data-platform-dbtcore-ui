#!/usr/bin/env bash
# One-time setup for a fresh Ubuntu/Debian VM. Run as root (the Deploy workflow runs it with sudo on the first
# deploy; run it yourself for a manual setup):
#   sudo SSH_PORT=22 bash vm-setup.sh
# Installs Docker and rsync, opens only SSH, 80 and 443 in the VM firewall, and creates /opt/dbtui (owned by the
# user who ran sudo, who joins the docker group) and /var/lib/dbtui.
set -euo pipefail
ssh_port="${SSH_PORT:-22}"
deploy_user="${SUDO_USER:-}"
export DEBIAN_FRONTEND=noninteractive
apt-get update && apt-get install -y ca-certificates curl ufw rsync
command -v docker >/dev/null || curl -fsSL https://get.docker.com | sh
mkdir -p /var/lib/dbtui/workspaces /var/lib/dbtui/data /opt/dbtui
if [ -n "$deploy_user" ] && [ "$deploy_user" != root ]; then
  usermod -aG docker "$deploy_user"
  chown "$deploy_user": /opt/dbtui
fi
ufw allow "$ssh_port"/tcp && ufw allow 80/tcp && ufw allow 443/tcp && ufw --force enable
touch /opt/dbtui/.vm-ready
echo "Done. The Deploy workflow (docs/infrastructure/deploy.md) copies the sources and starts the stack."
echo "By hand: copy the repository to /opt/dbtui, create infrastructure/prod/.env, run scripts/release.sh <sha>."

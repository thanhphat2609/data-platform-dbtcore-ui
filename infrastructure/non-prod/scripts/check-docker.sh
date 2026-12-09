#!/usr/bin/env bash
# Checks that Docker can be used (make up, dbt runs). Waits up to 60 s for the daemon,
# which Docker-in-Docker starts a little after the codespace opens.
# Exits 1 with how to fix it when Docker is missing or not running.
set -uo pipefail

fix_codespace() {
  {
    echo '  This codespace was not built from .devcontainer/devcontainer.json (it includes Docker-in-Docker).'
    echo '  Usually the build failed and Codespaces opened a "recovery" container instead.'
    echo '  Fix: Ctrl+Shift+P (Cmd+Shift+P on a Mac) -> "Codespaces: View Creation Log" to see why,'
    echo '       then "Codespaces: Full Rebuild Container".'
    echo '  More: docs/getting-started/codespaces.md#docker-is-missing'
  } >&2
}

if ! command -v docker >/dev/null 2>&1; then
  echo "Docker is not installed here." >&2
  if [ -n "${CODESPACES:-}" ]; then fix_codespace; else
    echo "  Install Docker (https://docs.docker.com/engine/install/) and run this again." >&2
  fi
  exit 1
fi

for _ in $(seq 1 30); do
  docker info >/dev/null 2>&1 && exit 0
  sleep 2
done

echo "Docker is installed but its daemon is not answering." >&2
if [ -n "${CODESPACES:-}" ]; then
  echo "  Try: sudo /usr/local/share/docker-init.sh  (starts it), or rebuild the container:" >&2
  fix_codespace
else
  echo "  Start Docker (Docker Desktop, or: sudo systemctl start docker) and run this again." >&2
fi
exit 1

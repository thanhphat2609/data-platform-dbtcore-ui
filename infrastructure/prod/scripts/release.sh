#!/usr/bin/env bash
# Build one release on the VM and start it. The Deploy workflow runs this after it has copied the sources:
#   bash scripts/release.sh <commit sha> [--no-cache]
# Needs infrastructure/prod/.env (the workflow writes it from GitHub secrets). Images are built here from
# apps/api and apps/web and tagged with the commit, so there is no registry to log in to and a rollback is
# a deploy of an older commit (its layers are usually still cached). Run from anywhere on the VM.
set -euo pipefail
cd "$(dirname "$0")/.."
sha="${1:?usage: release.sh <commit sha> [--no-cache]}"
no_cache="${2:-}"
[ -f .env ] || { echo "Missing .env: the Deploy workflow writes it (see docs/infrastructure/deploy.md)"; exit 1; }
root="$(cd ../.. && pwd)"
# The shell wins over .env, so these always name the images built below.
export API_IMAGE="dbtui-api:$sha" WEB_IMAGE="dbtui-web:$sha"
compose=(docker compose --env-file .env)

echo "Building images for $sha..."
docker build $no_cache --pull -t "$API_IMAGE" "$root/apps/api"
docker build $no_cache --pull -t "$WEB_IMAGE" "$root/apps/web"
# dbt images for MySQL and SQL Server (dbt-labs publishes none); cached layers make this quick after the first deploy.
bash "$root/infrastructure/dbt-images/build.sh"

"${compose[@]}" config -q
echo "Starting..."
"${compose[@]}" up -d --remove-orphans --wait --wait-timeout 180

# The API runs its database migrations at startup: ready means the database answers.
for _ in $(seq 1 30); do
  if "${compose[@]}" exec -T api python -c \
    "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/api/v1/ready', timeout=3)" 2>/dev/null; then
    ready=1
    break
  fi
  sleep 2
done
if [ -z "${ready:-}" ]; then
  echo "The API did not become ready in 60 s. Last log lines:" >&2
  "${compose[@]}" logs --tail 60 api >&2
  exit 1
fi
echo "$sha" > "$root/.release"
"${compose[@]}" ps

# Keep the three newest images of each (for a quick rollback), and drop build cache older than a week.
for repo in dbtui-api dbtui-web; do
  docker images "$repo" --format '{{.Repository}}:{{.Tag}}' | tail -n +4 | xargs -r docker rmi >/dev/null 2>&1 || true
done
docker builder prune -f --filter until=168h >/dev/null
echo "Released $sha"

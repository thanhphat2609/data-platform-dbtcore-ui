# Infrastructure overview

| | Non-prod | Prod |
|---|---|---|
| Runs on | GitHub Codespaces | One VM |
| Defined in | `.devcontainer/` + `infrastructure/non-prod/` | `infrastructure/prod/` |
| API and web | Native, hot reload | Containers behind Caddy |
| App database | SQLite file | PostgreSQL container with volume, secret password |
| dbt runs | Docker-in-Docker | Host Docker daemon |
| Warehouse | Sample Postgres container | Your real warehouse |
| TLS | Codespaces forwards ports over HTTPS | Caddy, automatic certificates |
| How it gets there | `.devcontainer/` builds the codespace | The Deploy workflow on every merge to `main` ([Deploy from GitHub](deploy.md)) |
| Sample data | `make demo` ([Demo](../getting-started/demo.md)) | None: your projects |
| Backups | None (start again with `make demo`) | `scripts/backup.sh`, daily systemd timer, `restore.sh` |
| Monitoring | `curl /api/v1/metrics` | Prometheus scrapes `/api/v1/metrics`; compose health check on `/api/v1/ready` |

Same Dockerfiles in both (prod builds them on the VM); only the wiring differs.

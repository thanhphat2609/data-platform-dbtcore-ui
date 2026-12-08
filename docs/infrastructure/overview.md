# Infrastructure overview

| | Non-prod | Prod |
|---|---|---|
| Runs on | GitHub Codespaces | One VM |
| Defined in | `.devcontainer/` + `infrastructure/non-prod/` | `infrastructure/prod/` |
| API and web | Native, hot reload | Containers behind Caddy |
| Postgres | Container, dev password | Container with volume, secret password |
| dbt runs | Docker-in-Docker | Host Docker daemon |
| Warehouse | Sample Postgres container | Your real warehouse |
| TLS | Codespaces forwards ports over HTTPS | Caddy, automatic certificates |

Same container images in both; only the wiring differs.

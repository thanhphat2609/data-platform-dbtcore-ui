# 0001 Build our own, inspired by existing projects

Status: accepted (2026-12-08)

**Context.** Open-source dbt Core UIs exist (see [reference projects](../research/reference-projects.md)). The closest, `data-diving/dbt-ui`, is MIT, FastAPI + React, and already has a scheduler, run history, git and lineage.

**Decision.** Do not fork. Write our own code and use those projects as references for features and UX. Our goals differ: API-token triggering, Docker-isolated runs, GitHub PR runs, and a stronger UI.

**Consequences.** Slower first milestone than forking; no upstream merge burden; no license obligation as long as we do not copy code (if we do, keep their MIT notice). We should re-read the references before each milestone to avoid reinventing solved problems.

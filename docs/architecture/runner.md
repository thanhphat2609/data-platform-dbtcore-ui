# The Runner

`apps/api/app/runner/base.py` defines `Runner`: `start`, `logs`, `wait`, `cancel`. Everything else (API, scheduler) talks to that interface.

Today there is one implementation, `DockerRunner` (`runner/docker.py`): `docker run --rm` on the VM's Docker daemon, with a project directory mounted at `/workspace`, CPU and memory limits, and secrets passed as `-e NAME` so values never show in process listings.

## Why an interface when we only have one runner

The team is small, so one VM is enough. But the choice of "where do runs execute" is the one most likely to change as usage grows, so it is the one worth isolating. Moving to Kubernetes Jobs, ECS or remote workers means adding another class that implements `Runner`. See [ADR 0003](../adr/0003-docker-runner-on-vm.md).

## Known limits of `DockerRunner`

- Concurrency is bounded by the VM; `DBTUI_MAX_CONCURRENT_RUNS` queues the rest (not enforced yet).
- In-process warehouses (DuckDB, SQLite) use the VM's CPU and memory; prefer remote warehouses.
- It needs the Docker socket; see the security note in [Prod (VM)](../infrastructure/prod-vm.md).

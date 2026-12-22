# The Runner

`apps/api/app/runner/base.py` defines `Runner`: `start`, `logs`, `wait`, `cancel`. Everything else (API, scheduler) talks to that interface.

Today there is one implementation, `DockerRunner` (`runner/docker.py`): `docker run --rm` on the VM's Docker daemon, with:

- the checkout mounted at `/workspace` and the generated `profiles.yml` mounted read-only;
- CPU and memory limits, and the API's own uid so the workspace can be cleaned up;
- secrets passed as `-e NAME`, so values never show in process listings;
- `--init` and `--stop-signal SIGINT`, so a cancel reaches dbt (as Ctrl-C, which cancels its open queries) instead of waiting for `docker stop`'s kill timeout.

Cancel retries `docker stop` until the container exists, because a cancel can arrive while `docker run` is still pulling the image.

The `RunManager` (`runs/manager.py`) is the caller for runs. Two others start short containers through the same interface: `StudioDbt` (`studio/dbt.py`: compile, preview and the terminal) and `ConnectionTester` (`connections/tester.py`: `dbt debug` for the Test connection button). It owns the queue, the timeout, the log file and the final status. A run with several steps calls the runner once per step, in order, on the same checkout.

## Why an interface when we only have one runner

The team is small, so one VM is enough. But the choice of "where do runs execute" is the one most likely to change as usage grows, so it is the one worth isolating. Moving to Kubernetes Jobs, ECS or remote workers means adding another class that implements `Runner`. See [ADR 0003](../adr/0003-docker-runner-on-vm.md).

## Known limits of `DockerRunner`

- Concurrency is bounded by the VM; `DBTUI_MAX_CONCURRENT_RUNS` (default 2) queues the rest.
- Runs live in the API process: an API restart marks active runs as failed.
- In-process warehouses (DuckDB, SQLite) use the VM's CPU and memory; prefer remote warehouses.
- It needs the Docker socket; see the security note in [Prod (VM)](../infrastructure/prod-vm.md).

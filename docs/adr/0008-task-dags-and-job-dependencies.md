# 0008 Task DAGs in jobs, and jobs that run after jobs

Status: accepted (2026-12-09)

**Context.** A job was a list of dbt commands run in order, stopping at the first failure. Teams orchestrate more than that: independent parts of a project (staging, snapshots, tests of one area) can run side by side, a flaky step deserves a retry, one failing branch should not stop unrelated work, and some jobs must wait for others (load, then transform, then report), as in Airflow. Options: embed Airflow or another orchestrator; call dbt once with a large selector and rely on its own threading; or model tasks and dependencies ourselves.

**Decision.**

- **A job is a DAG of tasks.** Each task is one allow-listed dbt command with a key, the keys it depends on, retries (0–3) and a retry delay. Tasks are validated on save (unique keys, known dependencies, no cycle). The older `steps` form is still accepted and becomes a chain, so existing clients and jobs keep working (migration 0004 converts stored jobs).
- **Runs execute the DAG in one checkout.** A task starts when all its dependencies have succeeded, up to the job's `max_parallel` (1–8). Each task runs in its own container with its own `DBT_TARGET_PATH`/`DBT_LOG_PATH` (`target/<task>`), so parallel dbt processes do not overwrite each other's manifests. A failed task makes its descendants `upstream_failed`; other branches continue; the run fails if any task failed. Cancel and the run timeout stop every running task. Per-task state lives in `run_tasks`; the combined log prefixes each task's lines with `[task]`.
- **One run per job at a time.** Later runs of the same job wait in the RunManager (pull request runs are exempt: they write to their own schema). Two runs of one job never write to one schema at once.
- **Jobs run after jobs** (`job_dependencies`). A downstream job starts when every job it runs after has succeeded since it last started that way (`deps_since`). The start is claimed with a conditional `UPDATE ... WHERE deps_since = :seen`, the same pattern as the scheduler (ADR 0006), so several API processes start it once. Pull request runs never start downstream jobs. Dependencies stay within a project and are checked for cycles.
- **The executor is plain asyncio** (`dag_executor.py`), knows nothing of dbt or Docker, and is unit-tested with fake tasks.

**Consequences.**

- Parallel tasks multiply warehouse load: `max_parallel` × the environment's dbt threads. `DBTUI_MAX_CONCURRENT_RUNS` still limits runs, not containers.
- Each task re-parses the project (separate target folders mean no shared partial parse). For small and medium projects this costs seconds; a shared parse step is a possible optimization.
- A downstream job starts from the moment its last upstream succeeds; there is no time window ("both succeeded today"). Schedules on the upstream jobs set the rhythm.
- No re-run of only the failed tasks yet, no per-task timeout, no sensors; these are on the roadmap.

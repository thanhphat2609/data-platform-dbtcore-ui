# 0009 Lineage and test results from run artifacts

Status: accepted (2026-12-09)

**Context.** Users want to see their project as a graph (what feeds what), whether each model and test passed last time, and the results of one run (which models failed, which tests warned, how long each took). dbt writes all of this to `manifest.json` and `run_results.json`, which every run already keeps per task. Options: store parsed nodes and results in the app database on each run; run `dbt docs generate` or a parse on demand; or read the kept artifacts when asked.

**Decision.**

- **Read the artifacts; store nothing new.** No new tables. `app/artifacts/` parses the subset of `manifest.json` (v10–v12, dbt 1.5+) and `run_results.json` it needs, tolerating unknown fields, and caches parses by file path and modification time.
- **Lineage of an environment** comes from the newest manifest among its last 30 finished runs that are not pull request runs (pull requests write to their own schema and may not be merged). Each node's status is its newest result across those runs, so a run that built one model does not hide the others' results. Tests attach to the model they test (`attached_node`, else their single dependency).
- **A run's results** are its tasks' `run_results.json`, in task order.
- **Selectors are dbt's syntax, evaluated in the browser** for the graph (`+x`, `x+`, `n+x+m`, `tag:`, `type:`, `package:`, globs, unions). Building a selection passes it to dbt as `build -s ...`, so dbt stays the authority on what runs.
- **An empty environment offers `dbt parse`**, which writes a manifest without touching the warehouse.

**Consequences.**

- Nothing to migrate, and history follows the artifacts' retention: deleting a run's artifacts removes it from lineage and history.
- Lineage reflects the code of the last run, not the branch tip; the page says which run it comes from. A scheduled parse would keep it current.
- Reads scan at most 30 runs' artifacts (cached), fine for one VM; cross-run queries (slowest models over a month) would need results stored in the database, which this does not rule out.
- Column-level lineage, exposures as first-class pages and `state:modified` comparisons are left for later.

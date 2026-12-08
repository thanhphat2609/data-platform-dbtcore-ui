# jaffle-mini

A tiny dbt project (2 seeds, 3 models, 7 tests) for trying the platform without your own warehouse.

It has no `profiles.yml`: the platform generates one per run from the environment's connection, using the `profile:` name in `dbt_project.yml` and the environment name as the target.

In Codespaces, point a project at this repository with subfolder `examples/jaffle-mini`, and a connection at the sample warehouse (`localhost:5433`, user `warehouse`, database `analytics`). See [docs/getting-started/codespaces.md](../../docs/getting-started/codespaces.md).

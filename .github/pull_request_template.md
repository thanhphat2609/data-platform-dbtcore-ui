## What and why

<!-- What changes, and the problem it solves. -->

## How it was tested

<!-- Commands run, results; screenshots for UI changes. -->

## Checklist

- [ ] Tests pass (`make test`; Postgres and `pytest -m docker` if the change touches the database or runs)
- [ ] UI changed → `make screenshots` and `docs/images` committed
- [ ] Architecture or data flow changed → Mermaid diagram updated in `README.md` and `docs/architecture/overview.md`
- [ ] `README.md` "Where things stand", `docs/architecture/codemap.md` and the roadmap are current
- [ ] No secrets in code, logs, argv or committed files

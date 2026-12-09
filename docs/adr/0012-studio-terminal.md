# 0012 The Studio terminal: dbt commands, not a shell

Status: accepted (2026-12-09)

**Context.** Compile and preview (ADR 0011) cover one model at a time. People also need to build what a model depends on into their own schema, run its tests, seed, or try a selector, as they would in a terminal next to dbt Cloud's IDE. A real shell per person would give them the container's network, any program in the image, and whatever the image can reach, and would need much stronger isolation than we have (milestone 9). What people ask of the terminal is dbt.

**Decision.**

- **A command line for dbt only.** The line is split like a shell would split it (`shlex`: quotes kept, nothing expanded), but no shell ever sees it: no pipes, variables, globbing or other programs. A leading `dbt` is optional. The subcommand must be one runs allow (`build`, `run`, `test`, `seed`, `show`, `ls`, …), with the same limits on arguments. Flags that would point dbt at another profile, target or folder (`--profiles-dir`, `--profile`, `--target`/`-t`, `--project-dir`, `--target-path`, `--log-path`, `--packages-install-path`) are refused.
- **The same container as compile and preview**: the person's working copy, a generated `profiles.yml` with secrets as `env_var()` and **their own schema**, through the `Runner` (`StudioDbt.stream`). dbt's own output is shown (not JSON), with `dbt deps` first when the project has packages and no `dbt_packages/`.
- **In the background, one at a time.** A command is a row in `studio_commands` (command, branch, schema, status, exit code) and a log file (`logs/studio/<id>.log`); the API answers `202` at once and the browser follows the log over SSE, like a run's. It can leave and come back, and cancel (dbt stops its queries, as for runs). While a command runs, the working copy's dbt lock is held: compile, preview, another command, switching branch, pulling and discarding answer `409`. Saving files stays possible. Commands that a restart interrupted end as failed.
- **Personal.** A person sees only their own commands and output (it can show their development data); a project's 20 most recent per person are listed.
- **Audited**: each command is recorded with its branch and text (`studio.command`), and each cancel. The UI says not to type secrets in commands.
- **Not runs.** Commands do not appear in run history, report no GitHub checks, and keep no artifacts for lineage.

**Consequences.**

- The isolation is that of runs: a container per command with CPU and memory limits, only the working copy and the profile mounted, no Docker socket, the run network. Hardening containers (read-only root, dropped capabilities, rootless Docker or a runner service) is milestone 9 and applies to runs and the Studio alike.
- `--vars` and other arguments can carry values into dbt; they are stored and audited as typed. Secrets belong in connections.
- Each command starts a container (a few seconds). A long-lived dbt process per person would be faster; it is not needed for what the terminal is used for (builds and tests).
- A full shell (or VS Code in the browser) stays out of scope until containers are isolated well enough to run arbitrary programs.

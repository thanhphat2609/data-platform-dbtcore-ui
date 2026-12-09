# 0011 The Studio: a working copy per person, compile and preview through the Runner

Status: accepted (2026-12-09)

**Context.** Changing a model so far meant a local dbt setup: clone, profiles, credentials, then push and wait for a pull request run. dbt Cloud's IDE lets people edit, compile and preview in the browser. We want the same without giving the browser a shell, and without a second way of running dbt. Options: edit through the git host's API (GitHub only, no compile); a full terminal or VS Code per person (milestone 8, needs strong isolation); or a server-side working copy per person, with compile and preview run like any other dbt command.

**Decision.**

- **One working copy per person and project**, a normal git clone in `workspace_dir/studio/<user>/<project>/repo`, on a branch they open or create (`studio_workspaces` stores the branch, the branch pull requests go into, the environment whose connection to use and the person's schema). Nobody else sees it; deleting the project deletes everyone's copies.
- **Files** are read and written through the API with paths relative to the repository: no absolute paths, no `..`, nothing under `.git`, and no symlink that resolves outside the copy. Text only, up to 1 MB per file. The list leaves out `target/`, `dbt_packages/`, `logs/` and the like, which are also excluded from commits (`.git/info/exclude`).
- **Git** runs with the project's repository access, given to each command through its environment as for runs (ADR 0005, `git_env`): the clone's remote URL never holds a credential. A commit is made as the signed-in person and **pushed at once**, so work does not sit only on the server. Branches that an environment deploys from take no Studio commits; the Studio is for feature branches. Switching branches or pulling is refused while there are uncommitted changes, and a pull that conflicts is rolled back.
- **Pull requests** go through the GitHub App when the project uses it (it needs *Pull requests: write* and, to push, *Contents: write*); otherwise, for github.com, the API returns the compare link that opens GitHub's own form.
- **Compile and preview** run `dbt --log-format json compile|show` in a container through the same `Runner` as runs, on the working copy, with a generated `profiles.yml` whose secrets are `env_var()` references and whose schema is **the person's own** (default `dbt_<name>`). A model is selected by its path (`path:models/x.sql`, tests left out); a scratch query goes in as `--inline`. The result (compiled SQL, rows, errors) is read from dbt's JSON events, so the format does not depend on how dbt prints a table. Commands are not runs: they do not appear in run history and are not audited, as they change nothing others see. Commits, pull requests and branch changes are audited.
- **Access**: the whole Studio needs the developer role, reading included, and a person (a session, or a token with an owner); project-limited tokens cannot use it.

**Consequences.**

- Disk per person and project (a full clone). Copies of people who left stay until the project is deleted; a clean-up is a hardening task.
- A preview runs the person's SQL with the chosen environment's warehouse credentials. Developers can already run jobs with them, so this gives no new rights; picking a dedicated development connection is the safer setup, and per-person warehouse credentials are a follow-up.
- Each compile starts a container (a few seconds). A long-lived dbt process per person (dbt's server or a terminal, milestone 8) would be faster.
- Merge conflicts are not resolved in the browser: pull refuses and the person resolves them elsewhere. Editing is single-user per copy; there is no live collaboration.

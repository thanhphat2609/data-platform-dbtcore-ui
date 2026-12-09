# GitHub: private repositories, pull requests and merges

Three independent pieces, each optional:

| You want | You need |
|---|---|
| Runs to clone a **private repository** | Repository access on the project: a deploy key, a token, or the GitHub App |
| Jobs to run on **pull requests and merges** | A webhook (repository webhook or the GitHub App's) and `DBTUI_GITHUB_WEBHOOK_SECRET` |
| The result as a **check on the pull request** | The GitHub App (`DBTUI_GITHUB_APP_ID` and its private key) |

The design and its trade-offs are in [ADR 0007](../adr/0007-github-integration.md).

## Private repositories

On **Projects**, each project has **Repository access**:

- **Public**: nothing stored. For public repositories, or ones the server can already reach.
- **Deploy key**: the server generates an SSH key pair and shows the public key. Add it to the repository as a read-only deploy key (GitHub: *Settings → Deploy keys → Add deploy key*, leave "Allow write access" off). Use an SSH URL, `git@github.com:org/repo.git`. **New key** replaces it.
- **Access token**: an HTTPS token with read access to the repository, for example a GitHub fine-grained token with *Contents: read-only* on that one repository. Use an `https://` URL. For GitLab or Bitbucket, set the username their tokens expect.
- **GitHub App**: short-lived installation tokens from the App below. The App must be installed on the repository. Use `https://github.com/org/repo.git`.

**Check access** lists the repository's branches with the stored credentials and warns about environments whose branch does not exist.

**The Studio pushes**, so it needs write access: a deploy key with "Allow write access", a token with *Contents: read and write*, or the GitHub App with Contents *Read and write*. With read-only access, runs work and Studio commits fail at the push (the commit stays in the working copy until it can be pushed). Branches that environments deploy from never take Studio commits; protect them on GitHub too.

Credentials are encrypted with `DBTUI_SECRET_KEY` and never returned by the API. Git receives them through its environment, or a key file readable only by the API user that is deleted after the clone.

**SSH host keys.** The first SSH connection to a host records its key in `DBTUI_DATA_DIR/ssh/known_hosts`; a changed key is refused afterwards. To pin keys before the first connection, write that file yourself, for example with the keys GitHub publishes at `https://api.github.com/meta` (`ssh_keys`), each line prefixed with `github.com `.

## Pull request and merge triggers

1. Set `DBTUI_GITHUB_WEBHOOK_SECRET` (`openssl rand -hex 32`) and `DBTUI_PUBLIC_URL` (the HTTPS address of the UI) on the server and restart the API. **Settings → GitHub** then shows the webhook URL, `https://<your domain>/api/v1/github/webhook`.
2. Either add a **repository webhook** (*Settings → Webhooks → Add webhook*, content type `application/json`, the same secret, events *Pull requests* and *Pushes*), or use the GitHub App below, which brings its own webhook.
3. On **Jobs**, open a job and tick **Run on pull requests into `<branch>`** and/or **Run on merges (pushes) to `<branch>`**. The branch is the job's environment branch.

What happens:

- A pull request into the branch (opened, new commits, reopened, ready for review) runs the job on the pull request's head commit, in the schema `<environment schema>_pr_<number>`. A newer push cancels the older run for that pull request. Draft pull requests wait.
- **Pull requests from forks do not run**: their code would run with your warehouse credentials.
- A push to the branch (usually a merge) runs the job on the pushed commit, in the environment's schema. If the job is already running, that push is skipped and logged.
- Runs show the trigger (*Pull request* or *Merge*), the pull request number with a link, and the schema they used.

**Use a separate CI environment.** A pull request's code runs dbt with the environment's connection. Point the CI job at an environment whose connection uses a warehouse user that can only create and write `*_pr_*` schemas, not your production schema.

Pull request schemas are not dropped automatically yet. Drop old `*_pr_*` schemas with a scheduled `dbt run-operation`, or by hand.

## The GitHub App (checks and App access)

1. On GitHub: *Settings → Developer settings → GitHub Apps → New GitHub App* (for an organization, under the organization's settings).
   - **Webhook URL**: from Settings → GitHub in the UI. **Webhook secret**: the value of `DBTUI_GITHUB_WEBHOOK_SECRET`.
   - **Repository permissions**: Checks *Read and write*, Contents *Read-only*, Pull requests *Read-only*, Metadata *Read-only*. For the Studio (commit, push and open pull requests), Contents and Pull requests *Read and write*.
   - **Subscribe to events**: *Pull request*, *Push*.
2. Create the App, note its **App ID**, and **Generate a private key** (a `.pem` file).
3. Install the App on the repositories your projects use.
4. On the server, set `DBTUI_GITHUB_APP_ID` and either `DBTUI_GITHUB_APP_PRIVATE_KEY_FILE` (prod: put the file under `/var/lib/dbtui`, `chmod 600`) or `DBTUI_GITHUB_APP_PRIVATE_KEY` (the PEM text; newlines may be written as `\n`). Restart the API.
5. **Settings → GitHub → Test connection** shows the App's name when the key works.

Each pull request or merge run then appears as a check named `dbtui / <job>` on the commit: queued, in progress, then passed, failed or cancelled, with **Details** linking to the run. Make it required in a branch ruleset to block merging until dbt passes.

For GitHub Enterprise Server, set `DBTUI_GITHUB_API_URL=https://<host>/api/v3`.

## Settings reference

| Variable | Purpose |
|---|---|
| `DBTUI_GITHUB_WEBHOOK_SECRET` | Verifies webhook deliveries. Without it, webhooks are refused (503) |
| `DBTUI_PUBLIC_URL` | Shown as the webhook URL; used for links from checks to runs |
| `DBTUI_GITHUB_APP_ID` | The App's ID |
| `DBTUI_GITHUB_APP_PRIVATE_KEY_FILE` / `DBTUI_GITHUB_APP_PRIVATE_KEY` | The App's private key (file path, or PEM text) |
| `DBTUI_GITHUB_API_URL` | `https://api.github.com` (default) or `https://<host>/api/v3` |

## Trying it in Codespaces

GitHub must reach the webhook URL. In Codespaces, make the API port public (or use a tunnel) only while testing, and use a throwaway webhook secret. You can also replay a delivery from the webhook's *Recent Deliveries* tab on GitHub.

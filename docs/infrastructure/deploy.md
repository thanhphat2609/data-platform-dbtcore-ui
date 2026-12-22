# Deploy to an Azure VM from GitHub

Merge to `main` and the app is on the VM. The **Deploy** workflow (`.github/workflows/deploy.yml`) starts by itself when CI passes on `main`; it copies the sources to the VM over SSH, builds the images there, starts the stack and checks that `https://<your domain>/api/v1/ready` answers. The decision and its trade-offs: [ADR 0014](../adr/0014-deploy-over-ssh-from-github-actions.md). Running the app afterwards (people, alerts, backups): [Run in production](../operations/production.md). The same stack by hand, without GitHub: [Prod (VM)](prod-vm.md).

## What a deploy does

1. **Plan**: takes the commit CI just passed (or the one you pick for a manual run), and checks it is on `main` and has a green CI run. If a newer commit has landed on `main` meanwhile, it stands down and the newer commit deploys.
2. **`.env`**: writes the VM's `.env` from GitHub secrets and variables (`scripts/render_prod_env.py`), and checks it with `docker compose config` before touching the VM. A missing secret fails here, naming the key, never printing a value.
3. **Fresh VM only**: installs Docker and rsync, opens only SSH, 80 and 443 in the VM's firewall, creates `/opt/dbtui` and `/var/lib/dbtui` (`scripts/vm-setup.sh`).
4. **Copy**: `rsync` of `apps/api`, `apps/web` and `infrastructure/prod` to `/opt/dbtui`, then the `.env` (mode 600).
5. **Release** (`scripts/release.sh`): builds the two images on the VM (tagged with the commit), starts the stack, waits until the API is ready (its database migrations run at start), keeps the three newest images and prunes old build cache.
6. **Check**: calls `https://<domain>/api/v1/ready` from GitHub, so a wrong DNS name, a closed port or a missing certificate shows up as a red run.

The VM never talks to GitHub and needs no registry login. The data (`pgdata`, `caddy_data`, `/var/lib/dbtui`) lives outside the release and survives every deploy.

## Set it up once

### 1. The VM in Azure

- **Image**: Ubuntu Server 22.04 or 24.04 LTS. **Size**: at least 2 vCPU and 4 GB of memory (the web image is built on the VM), and 64 GB of disk (images, build cache, run workspaces).
- **Administrator account**: SSH public key, user `azureuser` (the default). The user needs passwordless `sudo`, which Azure's default account has.
- **Public IP**: make it **Static**, and give it a **DNS name label** (Public IP address → Configuration). That gives a free name such as `dbtui.westeurope.cloudapp.azure.com`, which Caddy gets an HTTPS certificate for. With your own domain, create an `A` record to the IP instead.
- **Network security group**: allow inbound TCP **22**, **80** and **443**, nothing else. Port 80 is needed to get and renew the certificate. GitHub-hosted runners come from changing addresses, so SSH has to accept connections from anywhere; the key is the protection (password sign-in is off by default on Azure), and `vm-setup.sh` turns the VM's own firewall on.
- **Dedicate the VM to this app.** The API starts dbt containers through the Docker socket, which makes it root-equivalent on the VM ([Prod (VM) → Security](prod-vm.md#security)).

### 2. A key for the workflow

On your computer or in the codespace:

```bash
ssh-keygen -t ed25519 -N "" -C "dbtui-deploy" -f ~/.ssh/dbtui_deploy
```

Give Azure `~/.ssh/dbtui_deploy.pub` as the VM's SSH public key (or append it to `~/.ssh/authorized_keys` on the VM). The private key has no passphrase because no one is there to type it; it goes only to GitHub, as a secret.

### 3. GitHub secrets and variables

Either run the helper, which generates the app's secrets, sets everything and never prints a value:

```bash
bash infrastructure/prod/scripts/github-secrets.sh \
  --host <VM public IP> --domain <your DNS name> --key ~/.ssh/dbtui_deploy
```

It needs `gh` signed in as someone who can change the repository's settings (`gh auth status`). In a codespace, `gh` uses the codespace's own token, which usually cannot write secrets: run `unset GITHUB_TOKEN && gh auth login` first. Add `--enable` to turn deploys on at the same time. The new app secrets are also written to `~/dbtui-secrets-<date>.env` (mode 0600): move that file into your password manager, then delete it, because GitHub cannot show a secret again. Running the helper again keeps secrets that already exist, so it can never replace `DBTUI_SECRET_KEY`.

Or add them by hand: repository **Settings → Secrets and variables → Actions**.

| Name | Kind | Value |
|---|---|---|
| `PROD_VM_HOST` | secret | The VM's public IP or DNS name |
| `PROD_SSH_USER` | secret | `azureuser` |
| `PROD_SSH_PRIVATE_KEY` | secret | The contents of `~/.ssh/dbtui_deploy` |
| `PROD_SSH_KNOWN_HOSTS` | secret | `ssh-keyscan -t ed25519,ecdsa,rsa <host>` output: pins the VM's identity, so a stranger cannot take its place |
| `DBTUI_API_TOKENS` | secret | `openssl rand -hex 32`: what the sign-in page asks for when it creates the first admin |
| `DBTUI_SECRET_KEY` | secret | `openssl rand -base64 32 \| tr '+/' '-_'`: encrypts stored connection passwords. **Back it up**; losing it means re-entering every connection secret |
| `POSTGRES_PASSWORD` | secret | `openssl rand -hex 24` (letters and digits only) |
| `DOMAIN` | variable | The DNS name people will open |
| `PROD_SSH_PORT` | variable | Only if SSH is not on 22 |
| `PROD_DEPLOY_ENABLED` | variable | `true` turns deploys on. Until then the workflow does nothing, so merging it is safe |
| `DBTUI_DBT_IMAGES`, `DBTUI_MAX_CONCURRENT_RUNS`, `DBTUI_SESSION_HOURS`, `DBTUI_RUN_TIMEOUT_SECONDS`, `DBTUI_STUDIO_TIMEOUT_SECONDS`, `DBTUI_RUN_PIDS_LIMIT`, `DBTUI_GITHUB_API_URL` | variable | Optional, as in `.env.example` |
| `DBTUI_GITHUB_WEBHOOK_SECRET`, `DBTUI_GITHUB_APP_ID` | secret | Optional, for GitHub checks ([GitHub](github.md)). The App's `.pem` stays on the VM under `/var/lib/dbtui` |

Every key of `infrastructure/prod/.env.example` is read from the secret or variable of the same name, so a new setting needs no change to the workflow. A sensitive name stored as a variable is refused (variables are shown in logs).

### 4. Merge

Merging to `main` runs CI, and when CI passes, Deploy. The first run takes about 10 minutes (Docker install, image builds); later ones, 2 to 5. Watch it under **Actions → deploy**.

To deploy without a merge, or an older commit (a rollback): **Actions → deploy → Run workflow**, optionally a commit on `main` and "Rebuild without the cache".

### 5. First sign-in

Open `https://<your domain>`. The page asks for the bootstrap token (`DBTUI_API_TOKENS`), your name, an email and a password of 12 characters or more: that creates the first admin. Then follow [Run in production](../operations/production.md): people, notification channels, and the daily backup timer (`systemd/dbtui-backup.timer`, whose path `/opt/dbtui/infrastructure/prod` is where the workflow puts the files).

## Day to day

- **Logs**: `ssh azureuser@<host>`, then `cd /opt/dbtui/infrastructure/prod && docker compose --env-file .env logs -f api`.
- **Which commit runs**: `cat /opt/dbtui/.release`.
- **Change a setting**: edit the secret or variable on GitHub, then run the workflow. The `.env` on the VM is rewritten on every deploy, so a hand edit is lost.
- **Back up before a risky upgrade**: `bash scripts/backup.sh` ([Backups](../operations/production.md#backups-and-restore)). A rollback to an older commit does not undo database migrations the newer one ran; restore the backup for that.

## When a run fails

| Step | Message or symptom | Fix |
|---|---|---|
| Write the .env | `X is missing` | Add that secret or variable |
| SSH access | `Secret for … is not set` | Run the helper again, or add it by hand |
| SSH access | `Host key verification failed` | The VM was rebuilt: update `PROD_SSH_KNOWN_HOSTS` |
| SSH access | `Permission denied (publickey)` | The public key is not in `authorized_keys`, or the user name differs |
| SSH access | Timeout | Port 22 is not open in the network security group, or the IP is wrong |
| Prepare the VM | `sudo: a password is required` | The user needs passwordless sudo, or set the VM up by hand with `vm-setup.sh` |
| Build and start | Build error | The log shows the failing line; a build on the VM is the same Dockerfile CI builds |
| Build and start | `no space left on device` | `docker system prune -a` on the VM, or a bigger disk |
| Build and start | `The API did not become ready` | The last API log lines are printed; most often a bad `DBTUI_SECRET_KEY` or database password |
| Check the site | No answer in 3 minutes | DNS does not point at the VM, or 80 and 443 are closed; the app itself is running (`docker compose ps`) |

## Security notes

- Secrets are readable only by workflow runs of this repository; pull requests from forks get none. Anyone who can push a workflow change to `main` can read them, so protect `main` (a ruleset that requires the five CI checks and a pull request).
- The deploy key can run commands on the VM as `azureuser`, who is in the `docker` group, which is root-equivalent. Keep the key only in GitHub, and one key per VM.
- Secrets travel over SSH and live in `/opt/dbtui/infrastructure/prod/.env` (mode 600). They are never in argv, in logs or in the repository.
- Approval: the workflow deploys without a click. To require one, add `environment: production` to the `deploy` job and put required reviewers on that environment ([ADR 0014](../adr/0014-deploy-over-ssh-from-github-actions.md)).

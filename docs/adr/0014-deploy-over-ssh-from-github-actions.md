# ADR 0014: Deploy to the VM over SSH from GitHub Actions, building images on the VM

- Status: accepted
- Date: 2026-12-11

## Context

Production is one Azure VM running Docker Compose ([Prod (VM)](../infrastructure/prod-vm.md)). Until now a person copied the repository to the VM, filled in `.env` and ran `deploy.sh`, which pulls images that no workflow publishes. The goal: merging to `main` sets everything up on the VM, with no manual step and no secret in the repository. The repository is private, so a container registry would need a login on the VM, and the VM should not need GitHub access at all.

## Decision

A workflow, `.github/workflows/deploy.yml`, runs after CI succeeds on a push to `main`, and by hand for any commit on `main` (so a rollback is a deploy of an older commit). Only one runs at a time, and a run whose commit is no longer the tip of `main` stands down.

- **Settings** are GitHub secrets and variables, one per key of `.env.example`. `scripts/render_prod_env.py` writes the VM's `.env` from them and the workflow checks it with `docker compose config` before touching the VM. Sensitive names stored as variables, missing required keys and values the file cannot hold are refused without printing a value.
- **Transport** is SSH with a dedicated key and a pinned host key (`StrictHostKeyChecking yes`). The sources of `apps/api`, `apps/web` and `infrastructure/prod` are copied with `rsync --delete` into `/opt/dbtui` (the `.env` is not in the repository, so it is never deleted); the `.env` is written with mode 600. The VM holds no git checkout and no GitHub credential.
- **Build on the VM**: `scripts/release.sh <sha>` builds `dbtui-api:<sha>` and `dbtui-web:<sha>`, runs `docker compose up -d --wait`, waits for `/api/v1/ready` (migrations run at API start), keeps the three newest images and prunes build cache older than a week. The workflow then calls the public `/api/v1/ready`, which proves DNS, the firewall and the certificate.
- **A fresh VM** is prepared by the same workflow on its first run (`scripts/vm-setup.sh`: Docker, rsync, firewall, `/opt/dbtui`), marked by `/opt/dbtui/.vm-ready`.
- **Off switch**: nothing runs until the variable `PROD_DEPLOY_ENABLED` is `true`, so the file can be merged before the VM exists. `scripts/github-secrets.sh` sets the secrets from stdin and generates the app's own secrets only when they do not exist, because replacing `DBTUI_SECRET_KEY` would make stored connection passwords unreadable.

## Consequences

- No registry, no registry credentials, no GitHub access from the VM; the deployed code is exactly one Git commit, and `/opt/dbtui/.release` says which.
- Each deploy builds on the VM, so it takes minutes and needs 4 GB of memory and disk for images and cache. The images in production are not the bytes CI built (CI proves they build; the VM builds them again). Moving to a registry later changes only the build step of `release.sh` and CI.
- A deploy restarts the API: runs in progress are marked failed (and reported if their job asks) and the scheduler skips missed ticks rather than replaying them ([Run in production → Upgrades](../operations/production.md#upgrades)). Merge outside busy hours, or turn the variable off while something long runs.
- GitHub-hosted runners reach the VM from changing addresses, so port 22 is open to the internet, protected by the key alone. If that is not acceptable, a self-hosted runner on the VM replaces SSH.
- Anyone who can change a workflow on `main` can read the secrets and run commands on the VM through the deploy key. Protect `main`.
- Rolling back does not undo database migrations; take a backup before an upgrade that adds one.

## Alternatives considered

- **Build in CI, push to GHCR, pull on the VM.** Faster deploys and identical images, but the private repository's packages need a token on the VM and a registry to look after. The next step if deploy time matters.
- **A self-hosted runner on the VM.** No open SSH port, but a long-running agent with the Docker socket on the machine; SSH keeps the VM free of it.
- **Azure CLI (`az vm run-command`) from the workflow.** Needs an Azure service principal as well as GitHub secrets, and ties the deploy to Azure.
- **A GitHub environment with required reviewers.** Gives named approvers and an audit trail: add `environment: production` to the `deploy` job. Left out to keep the setup small, as in the earlier ingestion project.
- **Deploy on every merge without the off switch.** A merge before the VM and secrets exist would fail every run.

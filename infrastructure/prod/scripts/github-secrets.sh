#!/usr/bin/env bash
# Set the GitHub secrets and variables the Deploy workflow needs (docs/infrastructure/deploy.md). Run it where
# `gh` is signed in as someone who can change this repository's settings (gh auth login; gh auth status).
#
#   bash infrastructure/prod/scripts/github-secrets.sh --host 20.1.2.3 --domain dbtui.westeurope.cloudapp.azure.com \
#       --key ~/.ssh/dbtui_deploy [--user azureuser] [--port 22] [--repo owner/name] [--enable]
#
# - Values go to GitHub through stdin: never in argv, never printed. GitHub cannot show a secret again.
# - The app's own secrets (API token, database password, DBTUI_SECRET_KEY) are generated here, only when they do
#   not exist yet, so running this again never replaces them (replacing DBTUI_SECRET_KEY would make every stored
#   connection password unreadable). Newly generated values are also saved to ~/dbtui-secrets-<date>.env (mode
#   0600): move that file into your password manager, then delete it.
# - --enable also sets PROD_DEPLOY_ENABLED=true: the next merge to main (or a manual run) deploys.
set -euo pipefail

host="" domain="" key="" user="azureuser" port="22" repo="" enable=""
while [ $# -gt 0 ]; do
  case "$1" in
    --host) host="${2:?}"; shift 2 ;;
    --domain) domain="${2:?}"; shift 2 ;;
    --key) key="${2:?}"; shift 2 ;;
    --user) user="${2:?}"; shift 2 ;;
    --port) port="${2:?}"; shift 2 ;;
    --repo) repo="${2:?}"; shift 2 ;;
    --enable) enable=1; shift ;;
    *) echo "Unknown option: $1" >&2; exit 2 ;;
  esac
done
[ -n "$host" ] && [ -n "$domain" ] && [ -n "$key" ] || { sed -n 2,4p "$0" | sed 's/^# \{0,1\}//' >&2; exit 2; }
[ -f "$key" ] || { echo "No such key file: $key" >&2; exit 1; }
case "$port" in '' | *[!0-9]*) echo "--port must be a number" >&2; exit 2 ;; esac
command -v gh >/dev/null || { echo "gh is not installed (a rebuilt codespace has it)" >&2; exit 1; }
gh auth status >/dev/null 2>&1 || { echo "gh is not signed in: run gh auth login" >&2; exit 1; }
repo="${repo:-$(gh repo view --json nameWithOwner -q .nameWithOwner)}"

grep -q 'BEGIN .*PRIVATE KEY' "$key" || { echo "$key is not a private key (is it the .pub file?)" >&2; exit 1; }
ssh-keygen -y -P "" -f "$key" >/dev/null 2>&1 \
  || { echo "$key has a passphrase: make a key for CI without one (ssh-keygen -t ed25519 -N '')" >&2; exit 1; }

echo "Repository: $repo"
existing="$(gh secret list --repo "$repo" --json name -q '.[].name')"
umask 077
backup="$HOME/dbtui-secrets-$(date +%Y%m%d).env"
generated=0

set_secret() { # name, value on stdin
  gh secret set "$1" --repo "$repo" >/dev/null && echo "  set secret   $1"
}
generate() { # name, command that prints the value
  if grep -qx "$1" <<<"$existing"; then
    echo "  kept secret  $1 (already set)"
    return
  fi
  local value
  value="$("${@:2}")"
  printf '%s' "$value" | set_secret "$1"
  printf "%s='%s'\n" "$1" "$value" >> "$backup"
  generated=1
}

echo "Connection to the VM:"
known_hosts="$(ssh-keyscan -p "$port" -t ed25519,ecdsa,rsa "$host" 2>/dev/null)"
[ -n "$known_hosts" ] || { echo "Could not read the VM's host keys on $host:$port (is the VM up and SSH open?)" >&2; exit 1; }
echo "  host key fingerprints (compare with ssh-keygen -lf /etc/ssh/ssh_host_*_key.pub on the VM):"
ssh-keygen -lf - <<<"$known_hosts" | sed 's/^/    /'
printf '%s' "$host" | set_secret PROD_VM_HOST
printf '%s' "$user" | set_secret PROD_SSH_USER
printf '%s\n' "$known_hosts" | set_secret PROD_SSH_KNOWN_HOSTS
set_secret PROD_SSH_PRIVATE_KEY < "$key"

echo "The app's secrets:"
generate DBTUI_API_TOKENS openssl rand -hex 32
generate POSTGRES_PASSWORD openssl rand -hex 24
generate DBTUI_SECRET_KEY bash -c "openssl rand -base64 32 | tr '+/' '-_'" # a valid Fernet key

echo "Variables:"
gh variable set DOMAIN --repo "$repo" --body "$domain" && echo "  set variable DOMAIN"
gh variable set PROD_SSH_PORT --repo "$repo" --body "$port" && echo "  set variable PROD_SSH_PORT"
if [ -n "$enable" ]; then
  gh variable set PROD_DEPLOY_ENABLED --repo "$repo" --body true && echo "  set variable PROD_DEPLOY_ENABLED=true"
else
  echo "  PROD_DEPLOY_ENABLED not set: deploys stay off. Turn them on with:"
  echo "    gh variable set PROD_DEPLOY_ENABLED --repo $repo --body true"
fi

if [ "$generated" = 1 ]; then
  echo
  echo "New secrets were saved to $backup (mode 0600). GitHub cannot show them again:"
  echo "copy that file into your password manager (above all DBTUI_SECRET_KEY), then delete it."
  echo "DBTUI_API_TOKENS is what the sign-in page asks for when it creates the first admin."
fi

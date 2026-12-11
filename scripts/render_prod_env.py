#!/usr/bin/env python3
"""Write the VM's .env from GitHub Actions secrets and variables. Run by the Deploy workflow, never on the VM.

The keys are the ones in infrastructure/prod/.env.example. Each value comes from the secret of the same name, else
the variable of the same name, else it stays empty (the compose default then applies). The example's own values are
never copied. Extra fixed settings are added with --set KEY=VALUE.

    SECRETS_JSON='${{ toJSON(secrets) }}' VARS_JSON='${{ toJSON(vars) }}' \\
        python3 scripts/render_prod_env.py infrastructure/prod/.env.example OUT --set API_IMAGE=dbtui-api:abc

It lists every problem and never prints a value. It fails when:
- DOMAIN, DBTUI_API_TOKENS, DBTUI_SECRET_KEY or POSTGRES_PASSWORD is missing;
- a sensitive key (password, secret, token, key, private) is a variable: variables show in logs and the UI;
- a value holds a single quote or a line break (values are written single-quoted, taken literally);
- POSTGRES_PASSWORD is not letters and digits only (it goes into a database URL).
"""

import json
import os
import re
import sys

KEY_RE = re.compile(r"^#?\s*([A-Z][A-Z0-9_]*)=")
REQUIRED = ("DOMAIN", "DBTUI_API_TOKENS", "DBTUI_SECRET_KEY", "POSTGRES_PASSWORD")
SENSITIVE_RE = re.compile(r"PASSWORD|SECRET|TOKEN|KEY|PRIVATE")


def example_keys(path: str) -> list[str]:
    """Every KEY= in the example file, commented-out ones too, once each, in file order."""
    keys: list[str] = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            match = KEY_RE.match(line)
            if match and match.group(1) not in keys:
                keys.append(match.group(1))
    return keys


def render(keys: list[str], secrets: dict, variables: dict, fixed: dict) -> tuple[list[str], list[str]]:
    lines: list[str] = []
    problems: list[str] = []
    for key in keys:
        if key in fixed:
            value = fixed[key]
        elif key in variables and key not in secrets and SENSITIVE_RE.search(key):
            problems.append(f"{key} is a variable: store it as a secret instead (variables show in logs)")
            continue
        else:
            value = secrets.get(key) or variables.get(key) or ""
        if not value:
            if key in REQUIRED:
                problems.append(f"{key} is missing: add it as a repository secret (DOMAIN: as a variable)")
            continue  # empty optional keys are left out: the compose default applies
        if "'" in value or "\n" in value or "\r" in value:
            problems.append(f"{key} holds a single quote or a line break, which the .env file cannot hold")
            continue
        if key == "POSTGRES_PASSWORD" and not value.isalnum():
            problems.append("POSTGRES_PASSWORD must be letters and digits only (it goes into a database URL)")
            continue
        lines.append(f"{key}='{value}'")
    for key in REQUIRED:
        if key not in keys:
            problems.append(f"{key} is not in the example file")
    return lines, problems


def main(argv: list[str]) -> int:
    args = [a for a in argv if not a.startswith("--set=")]
    fixed = dict(a.removeprefix("--set=").split("=", 1) for a in argv if a.startswith("--set="))
    if len(args) != 2:
        print("usage: render_prod_env.py EXAMPLE OUTPUT [--set=KEY=VALUE ...]", file=sys.stderr)
        return 2
    secrets = json.loads(os.environ.get("SECRETS_JSON") or "{}")
    variables = json.loads(os.environ.get("VARS_JSON") or "{}")
    lines, problems = render(example_keys(args[0]), secrets, variables, fixed)
    if problems:
        print("\n".join(f"error: {p}" for p in problems), file=sys.stderr)
        return 1
    fd = os.open(args[1], os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as out:
        out.write("# Written by the Deploy workflow from GitHub secrets. Change them there, not here.\n")
        out.write("\n".join(lines) + "\n")
    print(f"Wrote {len(lines)} settings to {args[1]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

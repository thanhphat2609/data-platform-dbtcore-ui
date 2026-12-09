"""Keep files small and lines short, so the code stays easy to read and change.

Run from the repository root: python scripts/check_structure.py
Limits (see CLAUDE.md): lines at most 120 characters; app files at most 300 lines, tests at most 400.
Split a file that grows past its limit (by responsibility), rather than raising the limit.
"""

import subprocess
import sys

MAX_LINE = 120
MAX_LINES = {"test": 400, "app": 300}
CODE = (".py", ".ts", ".tsx", ".mjs", ".css")
SKIP = ("apps/api/migrations/versions/",)  # generated-style migration scripts


def files() -> list[str]:
    out = subprocess.run(["git", "ls-files", "apps", "scripts"], capture_output=True, text=True, check=True).stdout
    return [f for f in out.splitlines() if f.endswith(CODE) and not f.startswith(SKIP)]


def main() -> int:
    problems = []
    for path in files():
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
        kind = "test" if "/tests/" in path or ".test." in path else "app"
        if len(lines) > MAX_LINES[kind]:
            problems.append(f"{path}: {len(lines)} lines (max {MAX_LINES[kind]} for {kind} files): split it")
        for number, line in enumerate(lines, start=1):
            if len(line) > MAX_LINE:
                problems.append(f"{path}:{number}: {len(line)} characters (max {MAX_LINE})")
    print("\n".join(problems) or "Structure OK")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())

"""The Studio terminal's command line: dbt commands only, never a shell.

A line like ``dbt build -s +orders --full-refresh`` is split like a shell would (quotes kept, nothing
expanded: no pipes, variables or globbing, because no shell ever sees it) and becomes dbt's arguments.
The subcommand must be one runs allow. Flags that would point dbt at another profile, target or
folder are refused, so a command works only on the person's working copy and schema.
"""

from __future__ import annotations

import shlex

from ..validation import check_dbt_command

MAX_LINE = 2000
# Where dbt reads its connection and writes its files: fixed by the Studio.
REFUSED_FLAGS = (
    "--profiles-dir",
    "--project-dir",
    "--profile",
    "--target",
    "-t",
    "--target-path",
    "--log-path",
    "--packages-install-path",
)


def parse_command(line: str) -> list[str]:
    """dbt arguments from a terminal line, or ValueError with a message for the person."""
    line = line.strip()
    if not line:
        raise ValueError("Type a dbt command, e.g. dbt build -s my_model")
    if len(line) > MAX_LINE or "\n" in line or "\r" in line:
        raise ValueError("Use one line of at most 2000 characters")
    try:
        args = shlex.split(line)
    except ValueError as exc:
        raise ValueError(f"Cannot read the command: {exc}") from None
    if args and args[0] == "dbt":
        args = args[1:]
    if not args:
        raise ValueError("Add a dbt subcommand, e.g. dbt build")
    for arg in args:
        name = arg.split("=", 1)[0]
        if name in REFUSED_FLAGS:
            raise ValueError(f"{name} is set by the Studio: your profile, schema and project folder are fixed")
    return check_dbt_command(args)

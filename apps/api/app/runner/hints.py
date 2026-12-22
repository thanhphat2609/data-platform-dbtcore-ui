"""Plain-language hints for docker's own error output (the run log shows docker's words first)."""

from __future__ import annotations

# Docker's failures only: "Unable to find image ... locally" is printed before every first pull, even one that works.
_MISSING_IMAGE = ("pull access denied", "No such image", "manifest unknown", "not found: manifest")


def missing_image_hint(line: str, image: str) -> str | None:
    """A line telling what to do when docker could not find the dbt image, or None for any other line."""
    if not any(marker in line for marker in _MISSING_IMAGE):
        return None
    if image.startswith("dbtui-dbt-"):  # built here, never pulled
        return (
            f"[dbtui] The dbt image {image} is not on this machine. It is built locally: run `make dbt-images` "
            "(production: it is built on every deploy). See docs/infrastructure/dbt-images.md"
        )
    return f"[dbtui] Docker cannot pull the dbt image {image}. Check the name and the network (DBTUI_DBT_IMAGES)."

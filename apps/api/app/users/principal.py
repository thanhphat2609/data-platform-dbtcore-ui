"""Who is calling, with which role, limited to which project."""

from dataclasses import dataclass

from fastapi import HTTPException

ROLES = ("viewer", "developer", "admin")
RANK = {role: i for i, role in enumerate(ROLES)}


def lower_role(a: str, b: str) -> str:
    return a if RANK[a] <= RANK[b] else b


@dataclass(frozen=True)
class Principal:
    kind: str  # user | token | bootstrap
    id: str | None  # user id, token id, or None for a bootstrap token
    name: str  # shown in the audit log and on runs, e.g. "ana@example.com" or "token ci (ana@example.com)"
    role: str
    user_id: str | None = None  # the user, or the token's owner
    project_id: str | None = None  # a token limited to one project

    def at_least(self, role: str) -> bool:
        return RANK[self.role] >= RANK[role]

    def sees(self, project_id: str | None) -> bool:
        return self.project_id is None or self.project_id == project_id

    def check_project(self, project_id: str | None, what: str) -> None:
        """A project-limited token gets 404 for anything outside its project, as if it did not exist."""
        if not self.sees(project_id):
            raise HTTPException(404, f"{what} not found")


SYSTEM = Principal(kind="bootstrap", id=None, name="bootstrap token", role="admin")

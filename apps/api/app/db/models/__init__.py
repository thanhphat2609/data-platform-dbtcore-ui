"""App tables. Portable between SQLite and PostgreSQL: plain types only (ADR 0004).

Connection   warehouse credentials, created in the UI (secrets encrypted)
Project      a git repository + the folder that holds dbt_project.yml
Environment  a project's deploy target (e.g. qa, prod): branch + connection + schema
Job          saved dbt tasks (a DAG) for one environment, on a schedule, GitHub events or other jobs
JobDependency  "run this job after those jobs succeed" (edges between jobs)
Run          one execution of a job's tasks in one environment (from a job or ad hoc)
RunTask      one task of a run: its command, dependencies and outcome
ApiToken     an API token created in the UI (only its SHA-256 hash is stored), with a role and optional project
User         someone who signs in: email, scrypt password hash, role (viewer, developer, admin)
UserSession  a signed-in browser (only the SHA-256 hash of its cookie is stored)
AuditEvent   who did what: every change made through the API, sign-ins and failed sign-ins
StudioWorkspace  one person's working copy of a project in the Studio: branch, dev environment and schema
StudioCommand    a dbt command someone ran in the Studio terminal, on their working copy (output in a log file)
NotificationChannel  where run outcomes are sent: a Slack or other webhook URL (encrypted), or email addresses
JobNotification      a channel a job reports to (Job.notify_on says which outcomes)
"""

from .base import Base, UTCDateTime, utcnow
from .jobs import Job, JobDependency, Run, RunTask
from .notifications import JobNotification, NotificationChannel
from .projects import Connection, Environment, Project
from .studio import StudioCommand, StudioWorkspace
from .users import ApiToken, AuditEvent, User, UserSession

__all__ = [
    "utcnow",
    "UTCDateTime",
    "Base",
    "Connection",
    "Project",
    "Environment",
    "Job",
    "JobDependency",
    "Run",
    "RunTask",
    "ApiToken",
    "User",
    "UserSession",
    "AuditEvent",
    "NotificationChannel",
    "JobNotification",
    "StudioWorkspace",
    "StudioCommand",
]

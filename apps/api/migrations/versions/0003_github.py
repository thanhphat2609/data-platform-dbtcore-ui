"""repository access per project, GitHub triggers on jobs, GitHub fields on runs

Revision ID: 0003
Revises: 0002
"""
import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("projects") as batch:
        batch.add_column(sa.Column("git_auth", sa.String(20), nullable=False, server_default="none"))
        batch.add_column(sa.Column("git_secret_encrypted", sa.Text, nullable=False, server_default=""))
        batch.add_column(sa.Column("git_public_key", sa.Text, nullable=False, server_default=""))
    with op.batch_alter_table("jobs") as batch:
        batch.add_column(sa.Column("run_on_pull_request", sa.Boolean, nullable=False, server_default=sa.false()))
        batch.add_column(sa.Column("run_on_merge", sa.Boolean, nullable=False, server_default=sa.false()))
    with op.batch_alter_table("runs") as batch:
        batch.add_column(sa.Column("requested_sha", sa.String(64), nullable=True))
        batch.add_column(sa.Column("pull_request", sa.Integer, nullable=True))
        batch.add_column(sa.Column("target_schema", sa.String(200), nullable=True))
        batch.add_column(sa.Column("github_repo", sa.String(200), nullable=True))
        batch.add_column(sa.Column("github_check_run_id", sa.BigInteger, nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("runs") as batch:
        for name in ("github_check_run_id", "github_repo", "target_schema", "pull_request", "requested_sha"):
            batch.drop_column(name)
    with op.batch_alter_table("jobs") as batch:
        batch.drop_column("run_on_merge")
        batch.drop_column("run_on_pull_request")
    with op.batch_alter_table("projects") as batch:
        batch.drop_column("git_public_key")
        batch.drop_column("git_secret_encrypted")
        batch.drop_column("git_auth")

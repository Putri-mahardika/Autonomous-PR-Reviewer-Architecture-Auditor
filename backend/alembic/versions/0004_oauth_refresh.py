"""Persist encrypted GitHub refresh credentials."""
import sqlalchemy as sa

from alembic import op

revision = "0004_oauth_refresh"
down_revision = "0003_pass_summary"
branch_labels = depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("encrypted_refresh_token", sa.Text()))
    for name in ("github_expires_at", "refresh_expires_at"):
        op.add_column("users", sa.Column(name, sa.DateTime(timezone=True)))


def downgrade() -> None:
    for name in ("encrypted_refresh_token", "github_expires_at", "refresh_expires_at"):
        op.drop_column("users", name)

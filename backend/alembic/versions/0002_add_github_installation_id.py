"""Add github_installation_id to repositories table.

Revision ID: 0002_add_github_installation_id
Revises: 0001_initial_schema
Create Date: 2026-12-27 19:20:00

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0002_add_github_installation_id"
down_revision: str | Sequence[str] | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "repositories",
        sa.Column("github_installation_id", sa.BigInteger(), nullable=True),
    )
    op.create_index(
        op.f("ix_repositories_github_installation_id"),
        "repositories",
        ["github_installation_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_repositories_github_installation_id"), table_name="repositories")
    op.drop_column("repositories", "github_installation_id")

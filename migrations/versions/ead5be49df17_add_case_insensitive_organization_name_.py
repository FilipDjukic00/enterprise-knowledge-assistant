"""Add case-insensitive organization name uniqueness.

Revision ID: ead5be49df17
Revises: 79ae74925d75
Create Date: 2026-12-24 19:34:56.259261
"""

from collections.abc import Sequence

from alembic import op

# Revision identifiers, used by Alembic.
revision: str = "ead5be49df17"
down_revision: str | Sequence[str] | None = "79ae74925d75"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Prevent organization names differing only by letter case."""

    op.execute(
        """
        CREATE UNIQUE INDEX uq_organizations_name_lower
        ON organizations (lower(name))
        """
    )


def downgrade() -> None:
    """Remove case-insensitive organization name uniqueness."""

    op.execute("DROP INDEX uq_organizations_name_lower")

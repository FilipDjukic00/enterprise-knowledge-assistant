"""Add organizations and tenant ownership

Revision ID: 79ae74925d75
Revises: 71c5e3e3d8a1
Create Date: 2026-12-21 21:44:11.360680
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "79ae74925d75"
down_revision: str | Sequence[str] | None = "71c5e3e3d8a1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add organizations and assign existing data to FinCore."""

    # 1. Create organizations table.
    op.create_table(
        "organizations",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )

    # 2. Create the initial demo organization.
    connection = op.get_bind()

    organization_id = connection.execute(
        sa.text(
            """
            INSERT INTO organizations (name)
            VALUES (:name)
            RETURNING id
            """
        ),
        {"name": "FinCore Financial Services"},
    ).scalar_one()

    # 3. Add nullable columns first.
    op.add_column(
        "users",
        sa.Column("organization_id", sa.Integer(), nullable=True),
    )
    op.add_column(
        "users",
        sa.Column("full_name", sa.String(length=150), nullable=True),
    )
    op.add_column(
        "users",
        sa.Column(
            "must_change_password",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )

    op.add_column(
        "documents",
        sa.Column("organization_id", sa.Integer(), nullable=True),
    )

    # 4. Assign existing users and documents to FinCore.
    connection.execute(
        sa.text(
            """
            UPDATE users
            SET
                organization_id = :organization_id,
                full_name = CASE email
                    WHEN 'employee@fincore.local' THEN 'Demo Employee'
                    WHEN 'risk.analyst@fincore.local' THEN 'Demo Risk Analyst'
                    WHEN 'admin@fincore.local' THEN 'Demo Admin'
                    ELSE left(split_part(email, '@', 1), 150)
                END
            """
        ),
        {"organization_id": organization_id},
    )

    connection.execute(
        sa.text(
            """
            UPDATE documents
            SET organization_id = :organization_id
            """
        ),
        {"organization_id": organization_id},
    )

    # 5. Make organization and full_name mandatory.
    op.alter_column(
        "users",
        "organization_id",
        existing_type=sa.Integer(),
        nullable=False,
    )
    op.alter_column(
        "users",
        "full_name",
        existing_type=sa.String(length=150),
        nullable=False,
    )
    op.alter_column(
        "documents",
        "organization_id",
        existing_type=sa.Integer(),
        nullable=False,
    )

    # 6. Add named foreign keys.
    op.create_foreign_key(
        "fk_users_organization_id_organizations",
        "users",
        "organizations",
        ["organization_id"],
        ["id"],
    )
    op.create_foreign_key(
        "fk_documents_organization_id_organizations",
        "documents",
        "organizations",
        ["organization_id"],
        ["id"],
    )

    # 7. Replace global checksum uniqueness with organization-level uniqueness.
    op.drop_constraint(
        "documents_checksum_key",
        "documents",
        type_="unique",
    )

    op.create_unique_constraint(
        "uq_documents_org_checksum",
        "documents",
        ["organization_id", "checksum"],
    )


def downgrade() -> None:
    """Remove organization ownership and restore global checksum uniqueness."""

    # Restore the original global checksum constraint.
    op.drop_constraint(
        "uq_documents_org_checksum",
        "documents",
        type_="unique",
    )

    op.create_unique_constraint(
        "documents_checksum_key",
        "documents",
        ["checksum"],
    )

    # Remove foreign keys.
    op.drop_constraint(
        "fk_documents_organization_id_organizations",
        "documents",
        type_="foreignkey",
    )
    op.drop_constraint(
        "fk_users_organization_id_organizations",
        "users",
        type_="foreignkey",
    )

    # Remove added columns.
    op.drop_column("documents", "organization_id")
    op.drop_column("users", "must_change_password")
    op.drop_column("users", "full_name")
    op.drop_column("users", "organization_id")

    # Remove organizations.
    op.drop_table("organizations")

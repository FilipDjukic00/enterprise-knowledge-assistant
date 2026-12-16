"""Make chunk search vector generated."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "71c5e3e3d8a1"
down_revision = "82408414e71f"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Replace nullable search vector with a generated column."""

    op.drop_index(
        "ix_chunks_search_vector",
        table_name="chunks",
    )

    op.drop_column("chunks", "search_vector")

    op.add_column(
        "chunks",
        sa.Column(
            "search_vector",
            postgresql.TSVECTOR(),
            sa.Computed(
                "to_tsvector('english'::regconfig, content)",
                persisted=True,
            ),
        ),
    )

    op.create_index(
        "ix_chunks_search_vector",
        "chunks",
        ["search_vector"],
        unique=False,
        postgresql_using="gin",
    )


def downgrade() -> None:
    """Restore the original nullable search vector column."""

    op.drop_index(
        "ix_chunks_search_vector",
        table_name="chunks",
    )

    op.drop_column("chunks", "search_vector")

    op.add_column(
        "chunks",
        sa.Column(
            "search_vector",
            postgresql.TSVECTOR(),
            nullable=True,
        ),
    )

    op.create_index(
        "ix_chunks_search_vector",
        "chunks",
        ["search_vector"],
        unique=False,
        postgresql_using="gin",
    )

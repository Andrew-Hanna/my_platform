"""phase 3b booklets

Revision ID: a7d2e9b41c60
Revises: c5cb9af77714
Create Date: 2026-11-28 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a7d2e9b41c60"
down_revision: str | Sequence[str] | None = "c5cb9af77714"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "booklets",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("owner_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "booklet_staff",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("booklet_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["booklet_id"], ["booklets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("booklet_id", "user_id"),
    )
    op.create_table(
        "booklet_units",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("booklet_id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("file_key", sa.String(length=300), nullable=True),
        sa.ForeignKeyConstraint(["booklet_id"], ["booklets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.alter_column(
        "access_grants", "session_id", existing_type=sa.Integer(), nullable=True
    )
    op.alter_column(
        "access_grants",
        "expires_at",
        existing_type=sa.DateTime(timezone=True),
        nullable=True,
    )
    op.add_column("access_grants", sa.Column("booklet_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "access_grants_booklet_id_fkey",
        "access_grants",
        "booklets",
        ["booklet_id"],
        ["id"],
        ondelete="CASCADE",
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(
        "access_grants_booklet_id_fkey", "access_grants", type_="foreignkey"
    )
    op.drop_column("access_grants", "booklet_id")
    op.execute("DELETE FROM access_grants WHERE session_id IS NULL")
    op.alter_column(
        "access_grants",
        "expires_at",
        existing_type=sa.DateTime(timezone=True),
        nullable=False,
    )
    op.alter_column(
        "access_grants", "session_id", existing_type=sa.Integer(), nullable=False
    )
    op.drop_table("booklet_units")
    op.drop_table("booklet_staff")
    op.drop_table("booklets")

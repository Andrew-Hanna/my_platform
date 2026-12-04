"""phase 5b course recording days

Revision ID: e8b3d1f07a25
Revises: c3f81a6d9e42
Create Date: 2026-12-04 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e8b3d1f07a25"
down_revision: str | Sequence[str] | None = "c3f81a6d9e42"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("courses", sa.Column("access_days", sa.Integer(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("courses", "access_days")

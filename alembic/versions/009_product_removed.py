"""Hide products an admin has deleted without dropping past orders.

Revision ID: 009_product_removed
Revises: 008_product_frozen
Create Date: 2026-12-04
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "009_product_removed"
down_revision: Union[str, None] = "008_product_frozen"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("products") as batch:
        batch.add_column(
            sa.Column(
                "is_removed",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )


def downgrade() -> None:
    with op.batch_alter_table("products") as batch:
        batch.drop_column("is_removed")

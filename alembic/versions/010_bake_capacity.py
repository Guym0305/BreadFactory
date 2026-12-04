"""Store the weekly loaf capacity so an admin can change it.

Revision ID: 010_bake_capacity
Revises: 009_product_removed
Create Date: 2026-12-04
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "010_bake_capacity"
down_revision: Union[str, None] = "009_product_removed"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "bakery_settings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("slot_capacity", sa.Integer(), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("bakery_settings")

"""Mark products that are delivered frozen.

Revision ID: 008_product_frozen
Revises: 007_order_item_variant
Create Date: 2026-12-04
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "008_product_frozen"
down_revision: Union[str, None] = "007_order_item_variant"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_FROZEN = (
    "Sourdough Pizza Base",
    "Khachapuri-Style Pastry, 100% Sourdough",
)


def upgrade() -> None:
    with op.batch_alter_table("products") as batch:
        batch.add_column(
            sa.Column(
                "is_frozen",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )
    names = ", ".join("'" + name.replace("'", "''") + "'" for name in _FROZEN)
    op.execute(f"UPDATE products SET is_frozen = true WHERE name_en IN ({names})")


def downgrade() -> None:
    with op.batch_alter_table("products") as batch:
        batch.drop_column("is_frozen")

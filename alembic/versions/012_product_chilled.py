"""Mark products that need refrigeration, starting with the carrot cake.

Revision ID: 012_product_chilled
Revises: 011_delivery_google_doc
Create Date: 2026-12-05
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "012_product_chilled"
down_revision: Union[str, None] = "011_delivery_google_doc"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_CHILLED = ("Carrot Cake Loaf with Cream Cheese and Pecans",)


def upgrade() -> None:
    with op.batch_alter_table("products") as batch:
        batch.add_column(
            sa.Column(
                "is_chilled",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )
    names = ", ".join("'" + name.replace("'", "''") + "'" for name in _CHILLED)
    op.execute(f"UPDATE products SET is_chilled = true WHERE name_en IN ({names})")


def downgrade() -> None:
    with op.batch_alter_table("products") as batch:
        batch.drop_column("is_chilled")

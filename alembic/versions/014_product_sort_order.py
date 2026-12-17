"""Store the shop display order of each product.

Revision ID: 014_product_sort_order
Revises: 013_order_alt_phone
Create Date: 2026-12-17
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "014_product_sort_order"
down_revision: Union[str, None] = "013_order_alt_phone"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# The order the shop used before this column existed.
_CATALOG_ORDER = (
    "100% Whole Spelt Sourdough",
    "100% Whole Spelt Sourdough with Seeds",
    "Classic Country Sourdough",
    "Country Sourdough with Olives & Lemon Zest",
    "Country Loaf with Onion & Sesame",
    "Sourdough Challah",
    "Ruta Wheat Loaf with Walnuts",
    "Japanese Milk Bread",
    "Sourdough Pizza Base",
    "Khachapuri-Style Pastry, 100% Sourdough",
    "Whole Spelt Crackers",
    "Gluten-Free Crackers",
    "Carrot Cake Loaf with Cream Cheese and Pecans",
    "Giant Brown-Butter Chocolate Chip Cookie",
)


def upgrade() -> None:
    with op.batch_alter_table("products") as batch:
        batch.add_column(
            sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0")
        )
    cases = []
    for index, name in enumerate(_CATALOG_ORDER):
        escaped = name.replace("'", "''")
        cases.append(f"WHEN name_en = '{escaped}' OR name = '{escaped}' THEN {index}")
    op.execute(
        "UPDATE products SET sort_order = CASE "
        + " ".join(cases)
        + " ELSE 1000 + id END"
    )


def downgrade() -> None:
    with op.batch_alter_table("products") as batch:
        batch.drop_column("sort_order")

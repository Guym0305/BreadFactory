"""Store an optional second phone on a delivery order.

Revision ID: 013_order_alt_phone
Revises: 012_product_chilled
Create Date: 2026-12-07
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "013_order_alt_phone"
down_revision: Union[str, None] = "012_product_chilled"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("orders") as batch:
        batch.add_column(sa.Column("alt_phone", sa.String(length=20), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("orders") as batch:
        batch.drop_column("alt_phone")

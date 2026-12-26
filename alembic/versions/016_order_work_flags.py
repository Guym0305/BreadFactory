"""Remember whether bags were packed and whether the delivery was handed over.

Revision ID: 016_order_work_flags
Revises: 015_customer_is_guest_uq
Create Date: 2026-12-26
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "016_order_work_flags"
down_revision: Union[str, None] = "015_customer_is_guest_uq"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("orders") as batch:
        batch.add_column(sa.Column("bags_packed", sa.Boolean(), nullable=False, server_default=sa.false()))
        batch.add_column(sa.Column("delivery_done", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    with op.batch_alter_table("orders") as batch:
        batch.drop_column("delivery_done")
        batch.drop_column("bags_packed")

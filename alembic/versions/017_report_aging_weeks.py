"""Report picker: how many weeks back to list delivery Fridays.

Revision ID: 017_report_aging_weeks
Revises: 016_order_work_flags
Create Date: 2026-12-27
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "017_report_aging_weeks"
down_revision: Union[str, None] = "016_order_work_flags"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("bakery_settings") as batch:
        batch.add_column(sa.Column("report_aging_weeks", sa.Integer(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("bakery_settings") as batch:
        batch.drop_column("report_aging_weeks")
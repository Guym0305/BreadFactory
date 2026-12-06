"""Map each delivery Friday to its Google Doc backup id.

Revision ID: 011_delivery_google_doc
Revises: 010_bake_capacity
Create Date: 2026-12-06
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "011_delivery_google_doc"
down_revision: Union[str, None] = "010_bake_capacity"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "delivery_google_docs",
        sa.Column("delivery_date", sa.Date(), primary_key=True),
        sa.Column("google_doc_id", sa.String(length=64), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("delivery_google_docs")
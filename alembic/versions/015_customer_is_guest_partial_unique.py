"""Move is_guest to customers and partial-unique phone/email for registered rows.

Revision ID: 015_customer_is_guest_partial_unique
Revises: 014_product_sort_order
Create Date: 2026-12-21
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "015_customer_is_guest_partial_unique"
down_revision: Union[str, None] = "014_product_sort_order"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    is_sqlite = bind.dialect.name == "sqlite"

    with op.batch_alter_table("customers") as batch:
        batch.add_column(sa.Column("is_guest", sa.Boolean(), nullable=True))

    if is_sqlite:
        op.execute(
            sa.text(
                "UPDATE customers SET is_guest = "
                "(SELECT is_guest FROM users WHERE users.customer_id = customers.id)"
            )
        )
        op.execute(sa.text("UPDATE customers SET is_guest = 0 WHERE is_guest IS NULL"))
    else:
        op.execute(
            sa.text(
                "UPDATE customers AS c SET is_guest = u.is_guest "
                "FROM users AS u WHERE u.customer_id = c.id"
            )
        )
        op.execute(sa.text("UPDATE customers SET is_guest = false WHERE is_guest IS NULL"))

    with op.batch_alter_table("customers") as batch:
        batch.alter_column("is_guest", nullable=False, server_default=sa.false())

    with op.batch_alter_table("users") as batch:
        batch.drop_column("is_guest")

    op.drop_index("ix_customers_email", table_name="customers")
    op.drop_index("ix_customers_phone", table_name="customers")
    op.create_index("ix_customers_phone", "customers", ["phone"], unique=False)
    op.create_index("ix_customers_email", "customers", ["email"], unique=False)

    guest_where = "is_guest = 0" if is_sqlite else "is_guest IS FALSE"
    op.execute(
        sa.text(
            f"CREATE UNIQUE INDEX ux_customers_phone_registered "
            f"ON customers (phone) WHERE {guest_where}"
        )
    )
    op.execute(
        sa.text(
            f"CREATE UNIQUE INDEX ux_customers_email_registered "
            f"ON customers (lower(email)) WHERE {guest_where}"
        )
    )


def downgrade() -> None:
    bind = op.get_bind()
    is_sqlite = bind.dialect.name == "sqlite"

    op.execute(sa.text("DROP INDEX IF EXISTS ux_customers_email_registered"))
    op.execute(sa.text("DROP INDEX IF EXISTS ux_customers_phone_registered"))

    op.drop_index("ix_customers_email", table_name="customers")
    op.drop_index("ix_customers_phone", table_name="customers")
    with op.batch_alter_table("customers") as batch:
        batch.create_index("ix_customers_phone", ["phone"], unique=True)
        batch.create_index("ix_customers_email", ["email"], unique=True)

    with op.batch_alter_table("users") as batch:
        batch.add_column(
            sa.Column("is_guest", sa.Boolean(), nullable=False, server_default=sa.false())
        )

    if is_sqlite:
        op.execute(
            sa.text(
                "UPDATE users SET is_guest = "
                "(SELECT is_guest FROM customers WHERE customers.id = users.customer_id)"
            )
        )
    else:
        op.execute(
            sa.text(
                "UPDATE users AS u SET is_guest = c.is_guest "
                "FROM customers AS c WHERE c.id = u.customer_id"
            )
        )

    with op.batch_alter_table("customers") as batch:
        batch.drop_column("is_guest")
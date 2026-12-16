"""Demand queue for new places (#57).

`place_requests` counts, per Kreis without local coverage, how often a PLZ
there was looked up, on which Berlin days first and last, and when the
Kreis went to the new-place task. Nothing about who asked.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "202612160029"
down_revision: str | None = "202612090028"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "place_requests",
        sa.Column("kreis", sa.Text(), primary_key=True),
        sa.Column("requests", sa.Integer(), nullable=False),
        sa.Column("first_requested_on", sa.Date(), nullable=False),
        sa.Column("last_requested_on", sa.Date(), nullable=False),
        sa.Column("sent_on", sa.Date(), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("place_requests")

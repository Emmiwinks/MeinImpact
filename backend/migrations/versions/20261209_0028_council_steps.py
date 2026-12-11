"""Mein Impact status: what came of tracked council decisions (#31).

`opportunity_council_steps` holds each meeting of a body on a tracked
decision with its OParl result. `opportunities.council_checked_at` is when
OParl was last read for it, `council_decision_url` the signed decision.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "202612090028"
down_revision: str | None = "202612090027"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "opportunities",
        sa.Column("council_checked_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "opportunities", sa.Column("council_decision_url", sa.Text(), nullable=True)
    )
    op.create_table(
        "opportunity_council_steps",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column(
            "opportunity_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("opportunities.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("agenda_item_url", sa.Text(), nullable=False),
        sa.Column("meeting_on", sa.Date(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("deciding", sa.Boolean(), nullable=False),
        sa.Column("result", sa.Text(), nullable=True),
        sa.UniqueConstraint(
            "opportunity_id", "agenda_item_url", name="uq_council_step_agenda_item"
        ),
    )
    op.create_index(
        "ix_opportunity_council_steps_opportunity_id",
        "opportunity_council_steps",
        ["opportunity_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_opportunity_council_steps_opportunity_id",
        table_name="opportunity_council_steps",
    )
    op.drop_table("opportunity_council_steps")
    op.drop_column("opportunities", "council_decision_url")
    op.drop_column("opportunities", "council_checked_at")

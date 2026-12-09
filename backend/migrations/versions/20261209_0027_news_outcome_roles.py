"""Mein Impact news: outcome rung, role and weight per item (#30).

`level` may now be `outcome` (the extra search once an action has ended).
`role` (result, development, reaction, preview) and `weight` (1-3) come
from the judge and decide what the app shows. Items found earlier keep
NULL in both and are ranked as a reaction of weight 2.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "202612090027"
down_revision: str | None = "202611240026"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "opportunity_news"


def upgrade() -> None:
    op.add_column(_TABLE, sa.Column("role", sa.Text(), nullable=True))
    op.add_column(_TABLE, sa.Column("weight", sa.SmallInteger(), nullable=True))
    op.drop_constraint("opportunity_news_level", _TABLE, type_="check")
    op.create_check_constraint(
        "opportunity_news_level",
        _TABLE,
        "level IN ('outcome', 'exact', 'issue', 'background')",
    )
    op.create_check_constraint(
        "opportunity_news_role",
        _TABLE,
        "role IS NULL OR role IN ('result', 'development', 'reaction', 'preview')",
    )
    op.create_check_constraint(
        "opportunity_news_weight", _TABLE, "weight IS NULL OR weight BETWEEN 1 AND 3"
    )


def downgrade() -> None:
    op.execute(f"DELETE FROM {_TABLE} WHERE level = 'outcome'")
    op.drop_constraint("opportunity_news_weight", _TABLE, type_="check")
    op.drop_constraint("opportunity_news_role", _TABLE, type_="check")
    op.drop_constraint("opportunity_news_level", _TABLE, type_="check")
    op.create_check_constraint(
        "opportunity_news_level",
        _TABLE,
        "level IN ('exact', 'issue', 'background')",
    )
    op.drop_column(_TABLE, "weight")
    op.drop_column(_TABLE, "role")

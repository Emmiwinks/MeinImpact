"""Demand for new places in Postgres (`place_requests`).

One row per Kreis without local coverage: a running count and two Berlin
days. Nothing about who asked.
"""

from datetime import date

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from meinimpact.infrastructure.models import PlaceRequestRecord


class PostgresPlaceRequestRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def commit(self) -> None:
        await self._session.commit()

    async def record(self, kreis: str, day: date) -> None:
        statement = insert(PlaceRequestRecord).values(
            kreis=kreis,
            requests=1,
            first_requested_on=day,
            last_requested_on=day,
        )
        await self._session.execute(
            statement.on_conflict_do_update(
                index_elements=[PlaceRequestRecord.kreis],
                set_={
                    "requests": PlaceRequestRecord.requests + 1,
                    "last_requested_on": day,
                },
            )
        )

    async def most_requested(self) -> list[str]:
        """Every Kreis ever asked for, most asked for first, then the oldest."""
        rows = await self._session.execute(
            select(PlaceRequestRecord.kreis).order_by(
                PlaceRequestRecord.requests.desc(),
                PlaceRequestRecord.first_requested_on,
                PlaceRequestRecord.kreis,
            )
        )
        return list(rows.scalars())

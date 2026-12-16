"""The new-place demand queue in Postgres (`place_requests`).

One row per Kreis without local coverage: a running count and two Berlin
days. Sending a Kreis to the new-place task claims its row first, so two
machines never start the same place twice.
"""

from dataclasses import dataclass
from datetime import date

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from meinimpact.infrastructure.models import PlaceRequestRecord


@dataclass(frozen=True, slots=True)
class PlaceRequest:
    kreis: str
    requests: int
    first_requested_on: date
    last_requested_on: date
    sent_on: date | None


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

    async def waiting(self, limit: int) -> list[str]:
        """Kreise not sent yet, most asked for first, then the oldest."""
        rows = await self._session.execute(
            select(PlaceRequestRecord.kreis)
            .where(PlaceRequestRecord.sent_on.is_(None))
            .order_by(
                PlaceRequestRecord.requests.desc(),
                PlaceRequestRecord.first_requested_on,
                PlaceRequestRecord.kreis,
            )
            .limit(limit)
        )
        return list(rows.scalars())

    async def sent_on(self, day: date) -> int:
        rows = await self._session.execute(
            select(func.count()).where(PlaceRequestRecord.sent_on == day)
        )
        return int(rows.scalar_one())

    async def claim(self, kreis: str, day: date) -> bool:
        """Marks the Kreis sent; False when another machine got there first."""
        result = await self._session.execute(
            update(PlaceRequestRecord)
            .where(
                PlaceRequestRecord.kreis == kreis,
                PlaceRequestRecord.sent_on.is_(None),
            )
            .values(sent_on=day)
            .returning(PlaceRequestRecord.kreis)
        )
        return result.scalar_one_or_none() is not None

    async def release(self, kreis: str) -> None:
        """Puts a Kreis back in the queue after its start failed."""
        await self._session.execute(
            update(PlaceRequestRecord)
            .where(PlaceRequestRecord.kreis == kreis)
            .values(sent_on=None)
        )

    async def all(self) -> list[PlaceRequest]:
        rows = await self._session.execute(
            select(PlaceRequestRecord).order_by(
                PlaceRequestRecord.sent_on.is_(None).desc(),
                PlaceRequestRecord.requests.desc(),
            )
        )
        return [
            PlaceRequest(
                r.kreis,
                r.requests,
                r.first_requested_on,
                r.last_requested_on,
                r.sent_on,
            )
            for r in rows.scalars()
        ]

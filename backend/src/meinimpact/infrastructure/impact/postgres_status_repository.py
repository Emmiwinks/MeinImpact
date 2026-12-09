"""Where tracked actions stand, in Postgres (#31).

Petitions and other actions need nothing new: their deadline, `active`
and signature count come with every registry sync. Council decisions get
their meetings and results from OParl in a scheduled round
(`services/impact_status`), claimed like the news search so two machines
never read the same paper at once.
"""

import uuid
from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sqlalchemy import ColumnElement, and_, delete, exists, not_, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from meinimpact.infrastructure.council.oparl_outcomes import (
    CouncilOutcome,
    CouncilStep,
)
from meinimpact.infrastructure.impact.status import (
    ImpactStatus,
    StatusFacts,
    status_of,
)
from meinimpact.infrastructure.listings.model import ActionKind
from meinimpact.infrastructure.models import CouncilStepRecord, OpportunityRecord

# A decided paper is still read this long after its deciding meeting: the
# signed decision is filed about a week later
SETTLED_AFTER = timedelta(days=14)


@dataclass(frozen=True, slots=True)
class ClaimedCouncilCheck:
    opportunity_id: uuid.UUID
    source_id: str
    external_id: str
    # Stored steps by agenda item, so settled ones cost no request
    known: Mapping[str, CouncilStep]
    # To give the claim back if the read fails
    previous_checked_at: datetime | None


def _final_result() -> ColumnElement[bool]:
    """SQL twin of `oparl_outcomes.is_final`."""
    result = CouncilStepRecord.result
    return and_(
        result.is_not(None),
        result != "",
        not_(result.ilike("vertagung%")),
        not_(result.ilike("%lesung%")),
    )


class PostgresImpactStatusRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def commit(self) -> None:
        await self._session.commit()

    async def claim_due(
        self, *, now: datetime, checked_before: datetime
    ) -> ClaimedCouncilCheck | None:
        """Takes the tracked council decision read longest ago (never read
        first) that is not settled yet, and marks it checked now, committed.
        None when none is due."""
        settled = exists().where(
            CouncilStepRecord.opportunity_id == OpportunityRecord.id,
            CouncilStepRecord.deciding.is_(True),
            _final_result(),
            CouncilStepRecord.meeting_on < (now - SETTLED_AFTER).date(),
        )
        record = await self._session.scalar(
            select(OpportunityRecord)
            .where(
                OpportunityRecord.tracked_since.is_not(None),
                OpportunityRecord.kind == ActionKind.DECISION.value,
                or_(
                    OpportunityRecord.council_checked_at.is_(None),
                    OpportunityRecord.council_checked_at < checked_before,
                ),
                not_(settled),
            )
            .order_by(OpportunityRecord.council_checked_at.asc().nulls_first())
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if record is None:
            return None
        previous = record.council_checked_at
        record.council_checked_at = now
        claim = ClaimedCouncilCheck(
            opportunity_id=record.id,
            source_id=record.source_id,
            external_id=record.external_id,
            known={
                s.agenda_item_url: s
                for s in (await self._steps([record.id]))[record.id]
            },
            previous_checked_at=previous,
        )
        await self._session.commit()
        return claim

    async def release(self, claim: ClaimedCouncilCheck) -> None:
        """Gives a claim back after a failed read, so it is due again."""
        await self._session.execute(
            update(OpportunityRecord)
            .where(OpportunityRecord.id == claim.opportunity_id)
            .values(council_checked_at=claim.previous_checked_at)
        )
        await self._session.commit()

    async def save(self, opportunity_id: uuid.UUID, outcome: CouncilOutcome) -> None:
        """Replaces the stored steps with what OParl says now. A signed
        decision once found stays, also if a later read misses it."""
        await self._session.execute(
            delete(CouncilStepRecord).where(
                CouncilStepRecord.opportunity_id == opportunity_id
            )
        )
        self._session.add_all(
            CouncilStepRecord(
                opportunity_id=opportunity_id,
                agenda_item_url=s.agenda_item_url,
                meeting_on=s.meeting_on,
                body=s.body,
                deciding=s.deciding,
                result=s.result,
            )
            for s in outcome.steps
        )
        if outcome.decision_url:
            await self._session.execute(
                update(OpportunityRecord)
                .where(OpportunityRecord.id == opportunity_id)
                .values(council_decision_url=outcome.decision_url)
            )
        await self._session.flush()

    async def feed(self, today: date) -> dict[uuid.UUID, ImpactStatus]:
        """The status of every tracked action, and of every one searched for
        news (searched before the mark was kept)."""
        result = await self._session.execute(
            select(OpportunityRecord).where(
                or_(
                    OpportunityRecord.tracked_since.is_not(None),
                    OpportunityRecord.news_checked_at.is_not(None),
                )
            )
        )
        records = result.scalars().all()
        steps = await self._steps([r.id for r in records])
        return {
            r.id: status_of(
                StatusFacts(
                    kind=r.kind,
                    active=r.active,
                    status=r.status,
                    closes_on=r.closes_on,
                    last_seen_on=r.last_seen_at.date(),
                    support_count=r.support_count,
                    support_goal=r.support_goal,
                ),
                steps=steps[r.id],
                decision_url=r.council_decision_url,
                today=today,
            )
            for r in records
        }

    async def _steps(
        self, opportunity_ids: list[uuid.UUID]
    ) -> defaultdict[uuid.UUID, tuple[CouncilStep, ...]]:
        grouped: defaultdict[uuid.UUID, list[CouncilStep]] = defaultdict(list)
        if opportunity_ids:
            result = await self._session.execute(
                select(CouncilStepRecord)
                .where(CouncilStepRecord.opportunity_id.in_(opportunity_ids))
                .order_by(CouncilStepRecord.meeting_on, CouncilStepRecord.id)
            )
            for r in result.scalars().all():
                grouped[r.opportunity_id].append(
                    CouncilStep(
                        agenda_item_url=r.agenda_item_url,
                        meeting_on=r.meeting_on,
                        body=r.body,
                        deciding=r.deciding,
                        result=r.result,
                    )
                )
        return defaultdict(tuple, {k: tuple(v) for k, v in grouped.items()})

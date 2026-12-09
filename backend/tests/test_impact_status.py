"""Where tracked actions stand (#31): the status rule, the stored council
steps, the OParl round, and the news feed that carries them."""

import uuid
from collections.abc import Mapping
from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from meinimpact.api.dependencies import (
    get_impact_news_repository,
    get_impact_status_repository,
)
from meinimpact.core.config import Settings
from meinimpact.infrastructure.council.oparl_outcomes import (
    CouncilOutcome,
    CouncilStep,
    OParlOutcomeReader,
)
from meinimpact.infrastructure.impact.postgres_news_repository import ImpactNews
from meinimpact.infrastructure.impact.postgres_status_repository import (
    PostgresImpactStatusRepository,
)
from meinimpact.infrastructure.impact.status import (
    CouncilStatus,
    ImpactStatus,
    StatusFacts,
    status_of,
)
from meinimpact.infrastructure.listings.model import ActionKind
from meinimpact.infrastructure.models import OpportunityRecord
from meinimpact.infrastructure.opportunities.postgres_opportunity_repository import (
    PostgresOpportunityRepository,
)
from meinimpact.main import create_app
from meinimpact.places.defs.dresden import COUNCIL as DRESDEN
from meinimpact.services.impact_status import run_status_round
from tests.listing_fakes import NOW, make_listing
from tests.test_oparl_outcomes import _server

TODAY = date(2026, 12, 9)
MOMENT = datetime(2026, 12, 9, 9, tzinfo=UTC)
DAY = timedelta(hours=20)


def _facts(**changes: object) -> StatusFacts:
    facts: dict[str, object] = {
        "kind": ActionKind.PETITION.value,
        "active": True,
        "status": "open",
        "closes_on": date(2027, 1, 31),
        "last_seen_on": date(2026, 12, 8),
        "support_count": 1234,
        "support_goal": 2500,
    }
    facts.update(changes)
    return StatusFacts(**facts)  # type: ignore[arg-type]


def _step(
    day: date, result: str | None, *, deciding: bool = True, body: str = "Stadtrat"
) -> CouncilStep:
    return CouncilStep(
        agenda_item_url=f"https://oparl.example/agendaitems/{day.isoformat()}{body}",
        meeting_on=day,
        body=body,
        deciding=deciding,
        result=result,
    )


# ── Status rule ───────────────────────────────────────────────────────────────


def test_open_petition_runs_with_its_count() -> None:
    status = status_of(_facts(), today=TODAY)

    assert status == ImpactStatus(
        ended=False,
        closes_on=date(2027, 1, 31),
        ended_on=None,
        support_count=1234,
        support_goal=2500,
        council=None,
    )


def test_petition_ends_at_its_deadline() -> None:
    status = status_of(_facts(closes_on=date(2026, 11, 30)), today=TODAY)

    assert (status.ended, status.ended_on) == (True, date(2026, 11, 30))
    assert status.support_count == 1234


def test_petition_gone_from_its_registry_ended_when_last_seen() -> None:
    status = status_of(_facts(active=False, closes_on=None), today=TODAY)

    assert (status.ended, status.ended_on) == (True, date(2026, 12, 8))


def test_petition_marked_closed_ended_on_an_unknown_day() -> None:
    status = status_of(_facts(status="closed"), today=TODAY)

    assert (status.ended, status.ended_on) == (True, None)


def test_decided_vote_shows_only_the_deciding_step() -> None:
    advisory = _step(date(2026, 11, 5), "Zustimmung", deciding=False, body="Ausschuss")
    decided = _step(date(2026, 11, 26), "Zustimmung mit Änderung")

    status = status_of(
        _facts(kind="decision", active=False, closes_on=date(2026, 11, 26)),
        steps=(advisory, decided),
        decision_url="https://oparl.example/beschluss.pdf",
        today=TODAY,
    )

    assert status == ImpactStatus(
        ended=True,
        closes_on=date(2026, 11, 26),
        ended_on=date(2026, 11, 26),
        support_count=None,
        support_goal=None,
        council=CouncilStatus(
            steps=(decided,), decision_url="https://oparl.example/beschluss.pdf"
        ),
    )


def test_postponed_vote_runs_on_to_its_next_meeting() -> None:
    steps = (
        _step(date(2026, 11, 5), "Zustimmung", deciding=False, body="Ausschuss"),
        _step(date(2026, 11, 26), "Vertagung"),
        _step(date(2026, 12, 17), None),
    )

    # Off the registry listing between meetings, still running
    status = status_of(
        _facts(kind="decision", active=False, closes_on=date(2026, 11, 26)),
        steps=steps,
        today=TODAY,
    )

    assert (status.ended, status.closes_on) == (False, date(2026, 12, 17))
    assert status.council == CouncilStatus(steps=steps, decision_url=None)


def test_vote_not_read_yet_keeps_its_meeting_day() -> None:
    status = status_of(
        _facts(kind="decision", closes_on=date(2026, 12, 17)), today=TODAY
    )

    assert (status.ended, status.closes_on, status.council) == (
        False,
        date(2026, 12, 17),
        None,
    )


# ── Stored steps and the OParl round ─────────────────────────────────────────


async def _tracked(
    session: AsyncSession, **papers: str
) -> dict[str, OpportunityRecord]:
    """Tracked opportunities by name. Each keyword's value is an OParl paper
    (a tracked council decision), or "" for a tracked petition."""
    await session.execute(
        update(OpportunityRecord).values(tracked_since=None, news_checked_at=None)
    )
    await PostgresOpportunityRepository(session).sync(
        [make_listing(name) for name in [*papers, "untracked"]],
        complete_source_ids=set(),
        observed_at=NOW,
    )
    result = await session.execute(
        select(OpportunityRecord).where(
            OpportunityRecord.external_id.in_([*papers, "untracked"])
        )
    )
    records = {r.external_id: r for r in result.scalars().all()}
    for name, paper in papers.items():
        record = records[name]
        record.tracked_since = date(2026, 11, 1)
        if paper:
            record.kind = ActionKind.DECISION.value
            record.source_id = DRESDEN.source_id
            record.external_id = paper
    await session.commit()
    return records


async def test_round_reads_tracked_decisions_and_the_feed_serves_them(
    committing_db_session: AsyncSession,
) -> None:
    records = await _tracked(
        committing_db_session, wind="vo/30796", luftbad="vo/30587", petition=""
    )
    repository = PostgresImpactStatusRepository(committing_db_session)
    http, _ = _server()

    summary = await run_status_round(
        repository,
        {DRESDEN.source_id: OParlOutcomeReader(http, DRESDEN)},
        recheck_after=DAY,
        now=lambda: MOMENT,
    )

    assert (summary.read, summary.stopped) == (2, "nothing_due")
    feed = await repository.feed(TODAY)
    assert set(feed) == {r.id for n, r in records.items() if n != "untracked"}
    wind = feed[records["wind"].id]
    assert (wind.ended, wind.closes_on) == (False, date(2026, 12, 17))
    assert wind.council is not None
    assert [s.result for s in wind.council.steps] == [
        "Vertagung",
        "Vertagung",
        "Vertagung",
        None,
    ]
    luftbad = feed[records["luftbad"].id]
    assert (luftbad.ended, luftbad.ended_on) == (True, date(2026, 11, 26))
    assert luftbad.council is not None
    assert [s.result for s in luftbad.council.steps] == ["Ersetzung"]
    assert luftbad.council.decision_url is not None
    assert feed[records["petition"].id].council is None

    # Read again only after `recheck_after`
    again = await run_status_round(
        repository,
        {DRESDEN.source_id: OParlOutcomeReader(http, DRESDEN)},
        recheck_after=DAY,
        now=lambda: MOMENT + timedelta(hours=1),
    )
    assert again.read == 0


async def test_settled_decision_is_not_read_again(
    committing_db_session: AsyncSession,
) -> None:
    records = await _tracked(committing_db_session, kita="vo/30602")
    repository = PostgresImpactStatusRepository(committing_db_session)
    await repository.save(
        records["kita"].id,
        CouncilOutcome(
            steps=(_step(date(2026, 11, 1), "Zustimmung"),), decision_url=None
        ),
    )
    await repository.commit()

    # Two weeks after the deciding meeting it is settled
    assert (
        await repository.claim_due(
            now=datetime(2026, 11, 16, tzinfo=UTC), checked_before=MOMENT
        )
    ) is None
    claim = await repository.claim_due(
        now=datetime(2026, 11, 10, tzinfo=UTC), checked_before=MOMENT
    )
    assert claim is not None
    assert list(claim.known) == [_step(date(2026, 11, 1), "x").agenda_item_url]


class _BrokenReader(OParlOutcomeReader):
    async def read(
        self,
        external_id: str,
        *,
        today: date,
        known: Mapping[str, CouncilStep] | None = None,
    ) -> CouncilOutcome | None:
        raise RuntimeError("OParl down")


async def test_failed_read_is_given_back(
    committing_db_session: AsyncSession,
) -> None:
    records = await _tracked(committing_db_session, wind="vo/30796")
    repository = PostgresImpactStatusRepository(committing_db_session)
    http, _ = _server()

    summary = await run_status_round(
        repository,
        {DRESDEN.source_id: _BrokenReader(http, DRESDEN)},
        recheck_after=DAY,
        now=lambda: MOMENT,
    )

    assert summary.stopped == "error"
    await committing_db_session.refresh(records["wind"])
    assert records["wind"].council_checked_at is None


async def test_decision_of_an_unknown_council_is_skipped(
    committing_db_session: AsyncSession,
) -> None:
    await _tracked(committing_db_session, wind="vo/30796")

    summary = await run_status_round(
        PostgresImpactStatusRepository(committing_db_session),
        {},
        recheck_after=DAY,
        now=lambda: MOMENT,
    )

    assert (summary.read, summary.skipped) == (0, 1)


# ── Feed endpoint ─────────────────────────────────────────────────────────────

_SEARCHED = uuid.UUID(int=1)
_NOT_SEARCHED = uuid.UUID(int=2)


class _FakeNews:
    async def feed(self) -> dict[uuid.UUID, ImpactNews]:
        return {_SEARCHED: ImpactNews(checked_at=MOMENT, items=())}


class _FakeStatus:
    async def feed(self, today: date) -> dict[uuid.UUID, ImpactStatus]:
        return {
            _SEARCHED: status_of(_facts(), today=TODAY),
            _NOT_SEARCHED: status_of(
                _facts(kind="decision", active=False, closes_on=date(2026, 11, 26)),
                steps=(_step(date(2026, 11, 26), "Ablehnung"),),
                decision_url="https://oparl.example/beschluss.pdf",
                today=TODAY,
            ),
        }


@pytest.fixture
def client() -> TestClient:
    app = create_app(Settings(jwt_secret="test-secret"))
    app.dependency_overrides[get_impact_news_repository] = _FakeNews
    app.dependency_overrides[get_impact_status_repository] = _FakeStatus
    return TestClient(app)


def test_news_feed_carries_every_tracked_action_with_its_status(
    client: TestClient,
) -> None:
    session = client.post(
        "/v1/auth/anonymous-session",
        json={"installation_id": str(uuid4()), "app_version": "0.1.0"},
    )
    headers = {"Authorization": f"Bearer {session.json()['access_token']}"}

    response = client.get("/v1/opportunities/news", headers=headers)

    assert response.status_code == 200
    assert response.json() == {
        "opportunities": [
            {
                "opportunity_id": str(_SEARCHED),
                "checked_at": "2026-12-09T09:00:00Z",
                "items": [],
                "ended": False,
                "closes_on": "2027-01-31",
                "ended_on": None,
                "support_count": 1234,
                "support_goal": 2500,
                "council": None,
            },
            {
                "opportunity_id": str(_NOT_SEARCHED),
                "checked_at": None,
                "items": [],
                "ended": True,
                "closes_on": "2026-11-26",
                "ended_on": "2026-11-26",
                "support_count": None,
                "support_goal": None,
                "council": {
                    "steps": [
                        {
                            "meeting_on": "2026-11-26",
                            "body": "Stadtrat",
                            "deciding": True,
                            "result": "Ablehnung",
                        }
                    ],
                    "decision_url": "https://oparl.example/beschluss.pdf",
                },
            },
        ]
    }

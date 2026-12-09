"""Storing news about tracked opportunities, and what the app is shown."""

import dataclasses
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from meinimpact.infrastructure.impact.news_ladder import (
    BACKGROUND,
    EXACT,
    ISSUE,
    OUTCOME,
    RESULT,
    JudgedHit,
    LadderResult,
    Rung,
    SearchHit,
    parse_published,
)
from meinimpact.infrastructure.impact.postgres_news_repository import (
    ImpactNews,
    ImpactNewsItem,
    PostgresImpactNewsRepository,
)
from meinimpact.infrastructure.models import OpportunityRecord
from meinimpact.infrastructure.opportunities.postgres_opportunity_repository import (
    PostgresOpportunityRepository,
)
from tests.listing_fakes import NOW, make_listing

FIRST = datetime(2026, 11, 11, 6, tzinfo=UTC)
SECOND = FIRST + timedelta(days=2)


def _judged(
    name: str, *, relevant: bool = True, published: str | None = None
) -> JudgedHit:
    return JudgedHit(
        hit=SearchHit(
            title=name,
            url=f"https://news.example/{name}",
            content=name,
            published_date=published,
        ),
        relevant=relevant,
        kind="news",
        reason="Über die Sache.",
    )


def _result(*rungs: tuple[str, tuple[JudgedHit, ...]]) -> LadderResult:
    return LadderResult(
        queries={},
        rungs=tuple(Rung(level=level, query="q", hits=hits) for level, hits in rungs),
    )


async def _opportunity(session: AsyncSession) -> OpportunityRecord:
    await PostgresOpportunityRepository(session).sync(
        [make_listing("a")], complete_source_ids={"src"}, observed_at=NOW
    )
    result = await session.execute(
        select(OpportunityRecord).where(OpportunityRecord.external_id == "a")
    )
    return result.scalar_one()


async def test_relevant_hits_accumulate_across_runs(db_session: AsyncSession) -> None:
    record = await _opportunity(db_session)
    repository = PostgresImpactNewsRepository(db_session)

    first = await repository.save(
        record.id,
        _result(
            (
                EXACT,
                (
                    _judged("mdr", published="Fri, 04 Sep 2026 15:04:45 GMT"),
                    _judged("werbung", relevant=False),
                ),
            )
        ),
        checked_at=FIRST,
    )
    # Same article again, plus a new one
    second = await repository.save(
        record.id,
        _result((ISSUE, (_judged("mdr"), _judged("dnn", published="2026-10-01")))),
        checked_at=SECOND,
    )

    assert (first, second) == (1, 1)
    news = await repository.news_for(record.id)
    assert news.checked_at == SECOND
    assert [(i.title, i.level, i.published_on) for i in news.items] == [
        ("dnn", ISSUE, date(2026, 10, 1)),
        ("mdr", EXACT, date(2026, 9, 4)),
    ]
    # The first find is kept
    assert news.items[1].found_at == FIRST


async def test_a_run_without_finds_still_counts_as_checked(
    db_session: AsyncSession,
) -> None:
    record = await _opportunity(db_session)
    repository = PostgresImpactNewsRepository(db_session)
    assert await repository.news_for(record.id) == ImpactNews(checked_at=None, items=())

    added = await repository.save(record.id, _result((EXACT, ())), checked_at=FIRST)

    assert added == 0
    assert await repository.news_for(record.id) == ImpactNews(
        checked_at=FIRST, items=()
    )


TODAY = FIRST.date()


def _item(
    title: str,
    level: str,
    *,
    published_on: date | None = TODAY,
    found_at: datetime = FIRST,
) -> ImpactNewsItem:
    return ImpactNewsItem(
        level=level,
        kind="news",
        url=f"https://news.example/{title}",
        title=title,
        snippet="",
        published_on=published_on,
        found_at=found_at,
    )


def test_specific_news_hides_background() -> None:
    news = ImpactNews(
        checked_at=FIRST,
        items=(_item("thema", BACKGROUND), _item("sache", EXACT), _item("ort", ISSUE)),
    )

    assert [i.title for i in news.shown(TODAY)] == ["sache", "ort"]


def test_background_alone_shows_one_item() -> None:
    news = ImpactNews(
        checked_at=FIRST,
        items=(_item("neu", BACKGROUND), _item("alt", BACKGROUND)),
    )

    assert [i.title for i in news.shown(TODAY)] == ["neu"]


def _days_ago(days: int) -> date:
    return TODAY - timedelta(days=days)


def test_stale_items_age_out_per_rung() -> None:
    news = ImpactNews(
        checked_at=FIRST,
        items=(
            _item("sache neu", EXACT, published_on=_days_ago(180)),
            _item("sache alt", EXACT, published_on=_days_ago(181)),
            _item("ort neu", ISSUE, published_on=_days_ago(90)),
            _item("ort alt", ISSUE, published_on=_days_ago(91)),
        ),
    )

    # Newest first
    assert [i.title for i in news.shown(TODAY)] == ["ort neu", "sache neu"]


def test_stale_specific_items_leave_room_for_fresh_background() -> None:
    news = ImpactNews(
        checked_at=FIRST,
        items=(
            _item("thema", BACKGROUND, published_on=_days_ago(30)),
            _item("sache", EXACT, published_on=_days_ago(200)),
        ),
    )

    assert [i.title for i in news.shown(TODAY)] == ["thema"]


def test_nothing_rather_than_stale_background() -> None:
    news = ImpactNews(
        checked_at=FIRST,
        items=(
            # The tester's example: a background item from July
            _item("krankschreibung", BACKGROUND, published_on=date(2026, 7, 14)),
            _item("ohne datum", BACKGROUND, published_on=None),
        ),
    )

    assert news.shown(TODAY) == ()


def test_undated_specific_items_count_from_the_day_they_were_found() -> None:
    news = ImpactNews(
        checked_at=FIRST,
        items=(
            _item("neu", EXACT, published_on=None, found_at=FIRST),
            _item(
                "alt",
                ISSUE,
                published_on=None,
                found_at=FIRST - timedelta(days=91),
            ),
        ),
    )

    assert [i.title for i in news.shown(TODAY)] == ["neu"]
    assert news.shown(TODAY + timedelta(days=181)) == ()


def test_published_dates_in_both_tavily_formats() -> None:
    assert parse_published("Fri, 16 Oct 2026 16:00:00 GMT") == date(2026, 10, 16)
    assert parse_published("2026-10-16T08:00:00Z") == date(2026, 10, 16)
    assert parse_published("gestern") is None
    assert parse_published(None) is None


async def test_outcome_items_keep_role_and_weight(db_session: AsyncSession) -> None:
    record = await _opportunity(db_session)
    repository = PostgresImpactNewsRepository(db_session)
    beschluss = dataclasses.replace(
        _judged("beschluss", published="2026-11-10"), role=RESULT, weight=3
    )

    await repository.save(record.id, _result((OUTCOME, (beschluss,))), checked_at=FIRST)
    news = await repository.news_for(record.id)

    [item] = news.items
    assert (item.level, item.role, item.weight) == (OUTCOME, RESULT, 3)
    assert news.shown(FIRST.date()) == (item,)

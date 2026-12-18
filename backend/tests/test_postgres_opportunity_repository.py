"""PostgresOpportunityRepository against the real database.

Uses the rolled-back `db_session` fixture; the repository never commits by
itself, so nothing leaks between tests.
"""

import uuid
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from meinimpact.infrastructure.ai import listing_enricher
from meinimpact.infrastructure.ai.bundler import Bundle, BundleOption
from meinimpact.infrastructure.ai.listing_enricher import Enrichment
from meinimpact.infrastructure.geo.locality import Reach
from meinimpact.infrastructure.models import OpportunityRecord, SupportSnapshotRecord
from meinimpact.infrastructure.opportunities.postgres_opportunity_repository import (
    EXPERT_ONLY_MAX_ACCESSIBILITY,
    EXPERT_ONLY_MAX_EVERYDAY_RELEVANCE,
    PostgresOpportunityRepository,
    shown_districts,
)
from tests.listing_fakes import NOW, make_listing

LATER = NOW + timedelta(days=2)
TODAY = date(2026, 11, 1)


def _relevant(
    region: str = "dresden",
    *,
    everyday_relevance: int = 4,
    accessibility: int = 5,
) -> Enrichment:
    return Enrichment(
        is_relevant=True,
        reason="Petition",
        region=region,
        everyday_relevance=everyday_relevance,
        accessibility=accessibility,
        title="Soll die Kita bleiben?",
        summary="Eine Kita soll schließen.",
        affected_tags=("Familie/Kinder",),
        lebenslagen=("eltern",),
        lebenslage_frei="Kita-Personal",
        districts=("Hellerau",),
        reach=Reach.NEIGHBOURHOOD,
        places=("Hellerau",),
        free_topic="Kita-Schließung",
        werte_relevanz={"wandel_tradition": -1.0},
        geld=(("kinder_bildung", 1),),
        anlass="Es werden weniger Kinder geboren.",
        pro_argumente=("Plätze",),
        personal_impact_snippets={"hat_kinder:true": "Betrifft dich."},
    )


async def _record(session: AsyncSession, external_id: str) -> OpportunityRecord:
    result = await session.execute(
        select(OpportunityRecord).where(OpportunityRecord.external_id == external_id)
    )
    return result.scalar_one()


async def test_sync_inserts_new_listings_as_pending(db_session: AsyncSession) -> None:
    repository = PostgresOpportunityRepository(db_session)

    result = await repository.sync(
        [make_listing("a", support_count=10), make_listing("b")],
        complete_source_ids={"src"},
        observed_at=NOW,
    )

    assert (result.inserted, result.updated, result.deactivated) == (2, 0, 0)
    assert {p.listing.external_id for p in result.pending} == {"a", "b"}
    record = await _record(db_session, "a")
    assert record.active
    assert record.first_seen_at == NOW
    assert record.support_count == 10
    assert record.is_relevant is None


async def test_unchanged_enriched_listing_is_not_pending_again(
    db_session: AsyncSession,
) -> None:
    repository = PostgresOpportunityRepository(db_session)
    first = await repository.sync(
        [make_listing("a")], complete_source_ids={"src"}, observed_at=NOW
    )
    [pending] = first.pending
    await repository.save_enrichment(
        pending.opportunity_id,
        _relevant(),
        input_hash=pending.input_hash,
        enriched_at=NOW,
    )

    again = await repository.sync(
        [make_listing("a")], complete_source_ids={"src"}, observed_at=LATER
    )
    changed = await repository.sync(
        [make_listing("a", title="Neuer Titel")],
        complete_source_ids={"src"},
        observed_at=LATER,
    )

    assert (again.inserted, again.updated, again.pending) == (0, 1, ())
    assert [p.listing.title for p in changed.pending] == ["Neuer Titel"]
    assert not changed.pending[0].version_outdated
    record = await _record(db_session, "a")
    assert record.first_seen_at == NOW
    assert record.last_seen_at == LATER


async def test_version_bump_is_told_apart_from_new_and_changed_listings(
    db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    repository = PostgresOpportunityRepository(db_session)
    first = await repository.sync(
        [make_listing("a"), make_listing("b")],
        complete_source_ids={"src"},
        observed_at=NOW,
    )
    for pending in first.pending:
        await repository.save_enrichment(
            pending.opportunity_id,
            _relevant(),
            input_hash=pending.input_hash,
            enriched_at=NOW,
        )

    monkeypatch.setattr(listing_enricher, "ENRICHMENT_VERSION", "next")
    bumped = await repository.sync(
        [make_listing("a"), make_listing("b", title="Neuer Titel"), make_listing("c")],
        complete_source_ids={"src"},
        observed_at=LATER,
    )

    assert not any(p.version_outdated for p in first.pending)
    assert {p.listing.external_id: p.version_outdated for p in bumped.pending} == {
        "a": True,
        "b": False,
        "c": False,
    }


async def test_vanished_listings_are_deactivated_only_for_complete_registries(
    db_session: AsyncSession,
) -> None:
    repository = PostgresOpportunityRepository(db_session)
    await repository.sync(
        [make_listing("a"), make_listing("b", source_id="other")],
        complete_source_ids={"src", "other"},
        observed_at=NOW,
    )

    result = await repository.sync([], complete_source_ids={"src"}, observed_at=LATER)

    assert result.deactivated == 1
    assert not (await _record(db_session, "a")).active
    assert (await _record(db_session, "b")).active  # "other" was not read fully


async def test_support_counts_are_snapshotted_per_run(db_session: AsyncSession) -> None:
    repository = PostgresOpportunityRepository(db_session)
    for observed_at, count in ((NOW, 10), (LATER, 25)):
        await repository.sync(
            [make_listing("a", support_count=count)],
            complete_source_ids={"src"},
            observed_at=observed_at,
        )

    record = await _record(db_session, "a")
    snapshots = await db_session.execute(
        select(SupportSnapshotRecord.observed_at, SupportSnapshotRecord.support_count)
        .where(SupportSnapshotRecord.opportunity_id == record.id)
        .order_by(SupportSnapshotRecord.observed_at)
    )
    assert snapshots.all() == [(NOW, 10), (LATER, 25)]
    assert record.support_count == 25


async def test_list_open_serves_relevant_active_unexpired_except_expert_only(
    db_session: AsyncSession,
) -> None:
    repository = PostgresOpportunityRepository(db_session)
    listings = [
        make_listing("open"),
        replace(make_listing("expired"), closes_on=date(2026, 10, 31)),
        replace(make_listing("closing-today"), closes_on=TODAY),
        make_listing("noise"),
        make_listing("niche"),
        make_listing("expert-only"),
        make_listing("unenriched"),
        make_listing("draft-place"),
    ]
    synced = await repository.sync(
        listings, complete_source_ids={"src"}, observed_at=NOW
    )
    special = {
        "noise": Enrichment(is_relevant=False, reason="Besichtigung"),
        # little everyday relevance, but understandable: still served
        "niche": _relevant(everyday_relevance=1, accessibility=3),
        "expert-only": _relevant(
            everyday_relevance=EXPERT_ONLY_MAX_EVERYDAY_RELEVANCE,
            accessibility=EXPERT_ONLY_MAX_ACCESSIBILITY,
        ),
        # A place not (yet) live: ingested and enriched, never served
        "draft-place": _relevant(region="wittenberg"),
    }
    for pending in synced.pending:
        if pending.listing.external_id == "unenriched":
            continue
        enrichment = special.get(pending.listing.external_id, _relevant())
        await repository.save_enrichment(
            pending.opportunity_id,
            enrichment,
            input_hash=pending.input_hash,
            enriched_at=NOW,
        )

    # Scoped to this test's rows: a local dev DB may hold real ingested data.
    opportunities = [
        o
        for o in await repository.list_open(TODAY)
        if o.source_url.startswith("https://example.org/")
    ]

    assert sorted(o.source_url.rsplit("/", 1)[-1] for o in opportunities) == [
        "closing-today",
        "niche",
        "open",
    ]
    opportunity = next(o for o in opportunities if o.source_url.endswith("/open"))
    assert opportunity.title == "Soll die Kita bleiben?"
    assert opportunity.region == "dresden"
    assert opportunity.districts == ("Hellerau",)
    assert (opportunity.reach, opportunity.places) == ("nachbarschaft", ("Hellerau",))
    assert opportunity.lebenslagen == ("eltern",)
    assert opportunity.werte_relevanz == {"wandel_tradition": -1.0}
    assert opportunity.geld == (("kinder_bildung", 1),)
    assert opportunity.anlass == "Es werden weniger Kinder geboren."
    assert opportunity.source_org == "src"  # unknown registry: id as name
    assert opportunity.personal_impact_snippets == {"hat_kinder:true": "Betrifft dich."}


async def test_bundles_are_stored_kept_and_cleared(db_session: AsyncSession) -> None:
    repository = PostgresOpportunityRepository(db_session)
    synced = await repository.sync(
        [make_listing("b1"), make_listing("b2"), make_listing("solo")],
        complete_source_ids={"src"},
        observed_at=NOW,
    )
    for pending in synced.pending:
        await repository.save_enrichment(
            pending.opportunity_id,
            _relevant(),
            input_hash=pending.input_hash,
            enriched_at=NOW,
        )
    ids = {p.listing.external_id: p.opportunity_id for p in synced.pending}
    bundle = Bundle(
        header="2 Petitionen · ähnliches Anliegen",
        title="Bleibt die Kita?",
        summary="Zwei Petitionen.",
        options={
            ids["b1"]: BundleOption("An die Stadt", "Will A."),
            ids["b2"]: BundleOption("An das Land", "Will B."),
        },
    )

    await repository.save_bundles(TODAY, described=[(bundle, "hash")], kept=())

    items = {i.id: i for i in await repository.bundle_items(TODAY)}
    assert items[ids["b1"]].bundle_id == items[ids["b2"]].bundle_id is not None
    assert items[ids["b1"]].bundle_input_hash == "hash"
    assert items[ids["solo"]].bundle_id is None
    served = {o.id: o for o in await repository.list_open(TODAY)}
    option = served[ids["b2"]].bundle
    assert option is not None
    assert (option.title, option.label, option.difference) == (
        "Bleibt die Kita?",
        "An das Land",
        "Will B.",
    )

    # Kept bundles stay; everything else leaves its bundle.
    await repository.save_bundles(TODAY, described=[], kept={ids["b1"], ids["b2"]})
    assert (await _record(db_session, "b1")).bundle_id is not None
    await repository.save_bundles(TODAY, described=[], kept=())
    assert (await _record(db_session, "b1")).bundle_id is None
    assert (await _record(db_session, "b2")).bundle_label is None


async def test_save_enrichment_for_unknown_id_raises(db_session: AsyncSession) -> None:
    repository = PostgresOpportunityRepository(db_session)
    with pytest.raises(LookupError):
        await repository.save_enrichment(
            uuid.uuid4(),
            _relevant(),
            input_hash="x",
            enriched_at=datetime.now(UTC),
        )


async def test_get_returns_one_opportunity_by_id(db_session: AsyncSession) -> None:
    repository = PostgresOpportunityRepository(db_session)
    await repository.sync(
        [make_listing("a")], complete_source_ids={"src"}, observed_at=NOW
    )
    record = await _record(db_session, "a")

    found = await repository.get(record.id)

    assert found is not None
    assert found.id == record.id
    assert await repository.get(uuid.uuid4()) is None


async def test_mark_tracked_keeps_the_first_day(db_session: AsyncSession) -> None:
    repository = PostgresOpportunityRepository(db_session)
    await repository.sync(
        [make_listing("a")], complete_source_ids={"src"}, observed_at=NOW
    )
    record = await _record(db_session, "a")

    assert await repository.mark_tracked(record.id, TODAY)
    assert await repository.mark_tracked(record.id, TODAY + timedelta(days=3))
    await db_session.refresh(record)

    assert record.tracked_since == TODAY
    assert not await repository.mark_tracked(uuid.uuid4(), TODAY)


def test_a_few_districts_are_shown_as_named() -> None:
    assert shown_districts(["Hellerau", "Klotzsche", "Weixdorf"]) == (
        "Hellerau",
        "Klotzsche",
        "Weixdorf",
    )


def test_many_districts_mean_the_whole_city() -> None:
    # A budget paper listing districts in its annex is about all of Dresden.
    assert shown_districts(["Hellerau", "Klotzsche", "Weixdorf", "Pieschen"]) == ()

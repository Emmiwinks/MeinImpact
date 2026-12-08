"""The Mein Impact news ladder: rungs, judging, Tavily request."""

import dataclasses
import json
from collections.abc import Sequence
from datetime import date, timedelta
from typing import Any

import httpx

from meinimpact.infrastructure.impact.news_ladder import (
    BACKGROUND,
    EXACT,
    ISSUE,
    MAX_AGE_DAYS,
    CappedSearch,
    ImpactSubject,
    NewsLadder,
    SearchHit,
    TavilySearch,
    is_fresh,
    parse_judgments,
    recent_first,
)

SUBJECT = ImpactSubject(
    kind="decision",
    title="Imbisspavillons auf der Prager Straße erhalten",
    summary="Der Stadtbezirksbeirat Altstadt berät.",
    organizer="Stadtbezirksbeirat Altstadt",
    locality="Dresden",
    source_url="https://www.ratsinfo-example.de/vo0050.asp?__kvonr=31070",
    since=date(2026, 5, 1),
)

QUERIES = {
    EXACT: "Imbisspavillons Prager Straße Dresden",
    ISSUE: "Imbisse Altstadt Dresden",
    BACKGROUND: "Innenstadt Gastronomie Dresden",
}


TODAY = date(2026, 6, 1)


def _hit(name: str, published: str | None = "2026-05-20") -> SearchHit:
    return SearchHit(
        title=name,
        url=f"https://news.example/{name}",
        content=name,
        published_date=published,
    )


class FakeCompleter:
    """Answers the query prompt with QUERIES; judges every hit whose title
    is in `relevant` as relevant news."""

    def __init__(self, relevant: set[str]) -> None:
        self._relevant = relevant

    async def complete_json(self, prompt: str) -> dict[str, Any]:
        if "Suchanfragen" in prompt:
            return dict(QUERIES)
        titles = [
            line.split("] ", 1)[1] for line in prompt.splitlines() if line[:1] == "["
        ]
        return {
            "results": [
                {"i": i, "relevant": title in self._relevant, "kind": "news"}
                for i, title in enumerate(titles)
            ]
        }


class FakeSearch:
    def __init__(self, hits: dict[str, list[SearchHit]]) -> None:
        self._hits = hits
        self.queries: list[str] = []
        self.since: dict[str, date] = {}
        self.excluded: Sequence[str] = ()

    async def search(
        self, query: str, *, since: date, exclude_domains: Sequence[str]
    ) -> list[SearchHit]:
        self.queries.append(query)
        self.since[query] = since
        self.excluded = exclude_domains
        return self._hits.get(query, [])


async def test_stops_at_the_first_rung_with_a_relevant_hit() -> None:
    search = FakeSearch({QUERIES[EXACT]: [_hit("mdr"), _hit("werbung")]})
    ladder = NewsLadder(FakeCompleter({"mdr"}), search)

    result = await ladder.run(SUBJECT, today=TODAY)

    assert search.queries == [QUERIES[EXACT]]
    assert [j.hit.title for j in result.items] == ["mdr"]


async def test_exhaustive_searches_every_rung() -> None:
    search = FakeSearch({QUERIES[EXACT]: [_hit("mdr")]})
    ladder = NewsLadder(FakeCompleter({"mdr"}), search)

    result = await ladder.run(SUBJECT, exhaustive=True, today=TODAY)

    assert search.queries == list(QUERIES.values())
    assert [r.level for r in result.rungs] == [EXACT, ISSUE, BACKGROUND]


async def test_background_alone_yields_at_most_one_item() -> None:
    search = FakeSearch(
        {QUERIES[BACKGROUND]: [_hit("dnn"), _hit("tag24")], QUERIES[EXACT]: []}
    )
    ladder = NewsLadder(FakeCompleter({"dnn", "tag24"}), search)

    result = await ladder.run(SUBJECT, today=TODAY)

    assert [j.hit.title for j in result.items] == ["dnn"]


async def test_nothing_found_is_an_empty_result() -> None:
    ladder = NewsLadder(FakeCompleter(set()), FakeSearch({}))

    assert (await ladder.run(SUBJECT, today=TODAY)).items == ()


async def test_excludes_social_media_and_the_actions_own_site() -> None:
    search = FakeSearch({})
    await NewsLadder(FakeCompleter(set()), search).run(SUBJECT, today=TODAY)

    assert "instagram.com" in search.excluded
    assert "ratsinfo-example.de" in search.excluded


async def test_each_rung_searches_back_only_as_far_as_its_max_age() -> None:
    search = FakeSearch({})
    subject = dataclasses.replace(SUBJECT, since=date(2025, 1, 1))
    ladder = NewsLadder(FakeCompleter(set()), search)

    await ladder.run(subject, exhaustive=True, today=TODAY)

    assert search.since == {
        QUERIES[EXACT]: TODAY - timedelta(days=MAX_AGE_DAYS[EXACT]),
        QUERIES[ISSUE]: TODAY - timedelta(days=MAX_AGE_DAYS[ISSUE]),
        QUERIES[BACKGROUND]: TODAY - timedelta(days=MAX_AGE_DAYS[BACKGROUND]),
    }


async def test_the_action_start_still_bounds_the_search() -> None:
    search = FakeSearch({})
    ladder = NewsLadder(FakeCompleter(set()), search)

    await ladder.run(SUBJECT, exhaustive=True, today=TODAY)

    # 2026-05-01 is later than today minus 180 or 90 days
    assert search.since[QUERIES[EXACT]] == date(2026, 5, 1)
    assert search.since[QUERIES[BACKGROUND]] == date(2026, 5, 2)


async def test_hits_tavily_returns_outside_the_window_are_dropped() -> None:
    search = FakeSearch(
        {
            QUERIES[EXACT]: [
                _hit("vor der aktion", "2026-04-30"),
                _hit("passt", "Fri, 15 May 2026 10:00:00 GMT"),
            ],
            QUERIES[BACKGROUND]: [_hit("juli 2025", "2025-07-14")],
        }
    )
    ladder = NewsLadder(FakeCompleter({"vor der aktion", "passt", "juli 2025"}), search)

    result = await ladder.run(SUBJECT, exhaustive=True, today=TODAY)

    by_level = {r.level: [j.hit.title for j in r.hits] for r in result.rungs}
    assert by_level[EXACT] == ["passt"]
    assert by_level[BACKGROUND] == []
    assert [j.hit.title for j in result.items] == ["passt"]


async def test_background_shows_the_newest_and_never_an_undated_hit() -> None:
    search = FakeSearch(
        {
            QUERIES[BACKGROUND]: [
                _hit("ohne datum", None),
                _hit("älter", "2026-05-10"),
                _hit("neuer", "2026-05-25"),
            ]
        }
    )
    ladder = NewsLadder(FakeCompleter({"ohne datum", "älter", "neuer"}), search)

    result = await ladder.run(SUBJECT, today=TODAY)

    assert [j.hit.title for j in result.rungs[-1].hits] == ["neuer", "älter"]
    assert [j.hit.title for j in result.items] == ["neuer"]


def test_specific_rungs_keep_undated_hits_after_dated_ones() -> None:
    hits = [_hit("ohne datum", None), _hit("datiert", "2026-05-20")]

    kept = recent_first(EXACT, hits, since=date(2026, 5, 1), today=TODAY)

    assert [h.title for h in kept] == ["datiert", "ohne datum"]


def test_freshness_per_rung() -> None:
    for level, days in MAX_AGE_DAYS.items():
        edge = TODAY - timedelta(days=days)
        assert is_fresh(level, edge, TODAY, TODAY)
        assert not is_fresh(level, edge - timedelta(days=1), TODAY, TODAY)
    assert is_fresh(EXACT, None, TODAY, TODAY)
    assert not is_fresh(EXACT, None, TODAY - timedelta(days=181), TODAY)
    assert not is_fresh(BACKGROUND, None, TODAY, TODAY)


async def test_capped_search_stops_calling_after_the_limit() -> None:
    inner = FakeSearch({"q": [_hit("a")]})
    capped = CappedSearch(inner, limit=2)

    results = [
        await capped.search("q", since=TODAY, exclude_domains=[]) for _ in range(3)
    ]

    assert [len(r) for r in results] == [1, 1, 0]
    assert inner.queries == ["q", "q"]
    assert capped.used == 2


def test_unjudged_garbled_and_own_pages_are_not_relevant() -> None:
    hits = [_hit("a"), _hit("b"), _hit("c"), _hit("d")]
    answer = {
        "results": [
            {"i": 0, "relevant": True, "kind": "news", "reason": "passt"},
            {"i": 1, "relevant": "yes", "kind": "news"},
            {"i": 2, "relevant": True, "kind": "action_page"},
            {"i": "3", "relevant": True},
        ]
    }

    judged = parse_judgments(answer, hits)

    assert [j.relevant for j in judged] == [True, False, False, False]
    assert judged[0].reason == "passt"
    assert judged[3].kind == "other"


async def test_tavily_sends_date_country_exclusions_and_parses_hits() -> None:
    sent: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        sent.update(json.loads(request.content))
        assert request.headers["Authorization"] == "Bearer key"
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "title": "Imbisse müssen weg",
                        "url": "https://www.mdr.de/x",
                        "content": "Die Pavillons ...",
                        "published_date": "2026-10-01",
                    },
                    {"title": "ohne url"},
                ]
            },
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    search = TavilySearch("key", client=client)

    hits = await search.search(
        "Imbisspavillons", since=date(2026, 5, 1), exclude_domains=["x.com"]
    )

    assert search.credits == 1
    assert sent["start_date"] == "2026-05-01"
    assert sent["country"] == "germany"
    assert sent["exclude_domains"] == ["x.com"]
    assert hits == [
        SearchHit(
            title="Imbisse müssen weg",
            url="https://www.mdr.de/x",
            content="Die Pavillons ...",
            published_date="2026-10-01",
        )
    ]


async def test_tavily_failure_is_no_hits() -> None:
    client = httpx.AsyncClient(
        transport=httpx.MockTransport(lambda _: httpx.Response(500))
    )

    search = TavilySearch("key", client=client)

    assert await search.search("x", since=date(2026, 5, 1), exclude_domains=[]) == []
    assert search.credits == 0

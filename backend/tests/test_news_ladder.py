"""The Mein Impact news ladder: rungs, judging, Tavily request."""

import dataclasses
import json
from collections.abc import Sequence
from datetime import date, timedelta
from typing import Any

import httpx

from meinimpact.infrastructure.impact.news_ladder import (
    BACKGROUND,
    DEVELOPMENT,
    EXACT,
    ISSUE,
    MAX_AGE_DAYS,
    OUTCOME,
    PREVIEW,
    REACTION,
    RESULT,
    SHOWN_MAX,
    CappedSearch,
    ImpactSubject,
    NewsLadder,
    SearchHit,
    TavilySearch,
    ended_on,
    is_fresh,
    parse_judgments,
    pick_shown,
    recent_first,
    story_key,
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


# --- Outcome search, roles and weights (#30) ---

OUTCOME_QUERY = "Stadtbezirksbeirat beschließt Imbisspavillons Prager Straße"
ENDED = dataclasses.replace(SUBJECT, ended_on=date(2026, 5, 20))


class LabellingCompleter:
    """Answers the query prompt with QUERIES plus an outcome query, and
    judges hits by title: `labels` maps a title to (role, weight)."""

    def __init__(self, labels: dict[str, tuple[str, int]]) -> None:
        self._labels = labels
        self.prompts: list[str] = []

    async def complete_json(self, prompt: str) -> dict[str, Any]:
        self.prompts.append(prompt)
        if "Suchanfragen" in prompt:
            return {**QUERIES, OUTCOME: OUTCOME_QUERY}
        titles = [
            line.split("] ", 1)[1] for line in prompt.splitlines() if line[:1] == "["
        ]
        return {
            "results": [
                {
                    "i": i,
                    "relevant": title in self._labels,
                    "kind": "news",
                    "role": self._labels.get(title, ("", 0))[0],
                    "weight": self._labels.get(title, ("", 0))[1],
                }
                for i, title in enumerate(titles)
            ]
        }


def test_an_action_has_ended_once_its_day_is_past() -> None:
    assert ended_on(date(2026, 5, 31), TODAY) == date(2026, 5, 31)
    assert ended_on(TODAY, TODAY) is None
    assert ended_on(None, TODAY) is None


async def test_an_ended_action_searches_its_outcome_first_without_stopping() -> None:
    search = FakeSearch(
        {
            OUTCOME_QUERY: [_hit("beschluss", "2026-05-21")],
            QUERIES[EXACT]: [_hit("kritik", "2026-05-25")],
        }
    )
    completer = LabellingCompleter({"beschluss": (RESULT, 3), "kritik": (REACTION, 2)})

    result = await NewsLadder(completer, search).run(ENDED, today=TODAY)

    # The outcome does not end the ladder; the exact find does
    assert search.queries == [OUTCOME_QUERY, QUERIES[EXACT]]
    # From a few days before the end day, not from the action start
    assert search.since[OUTCOME_QUERY] == date(2026, 5, 17)
    assert [r.level for r in result.rungs] == [OUTCOME, EXACT]
    assert [i.hit.title for i in result.items] == ["kritik", "beschluss"]
    assert "Abgeschlossen am: 2026-05-20" in completer.prompts[0]


async def test_an_open_action_never_searches_an_outcome() -> None:
    search = FakeSearch({})
    completer = LabellingCompleter({})

    await NewsLadder(completer, search).run(SUBJECT, today=TODAY)

    assert OUTCOME_QUERY not in search.queries
    assert '"outcome"' not in completer.prompts[0]


async def test_the_judge_labels_role_and_weight() -> None:
    search = FakeSearch({QUERIES[EXACT]: [_hit("mdr"), _hit("blog")]})
    completer = LabellingCompleter({"mdr": (DEVELOPMENT, 3)})

    result = await NewsLadder(completer, search).run(SUBJECT, today=TODAY)

    judged = {j.hit.title: j for j in result.rungs[0].hits}
    assert (judged["mdr"].role, judged["mdr"].weight) == (DEVELOPMENT, 3)
    assert (judged["blog"].role, judged["blog"].weight) == (None, None)
    assert "role" in completer.prompts[-1]


def test_unknown_roles_and_weights_fall_back() -> None:
    hits = [_hit("a"), _hit("b"), _hit("c")]
    answer = {
        "results": [
            {"i": 0, "relevant": True, "kind": "news", "role": "?", "weight": 7},
            {"i": 1, "relevant": True, "kind": "news", "weight": True},
            {"i": 2, "relevant": False, "kind": "news", "role": RESULT, "weight": 3},
        ]
    }

    judged = parse_judgments(answer, hits)

    assert [(j.role, j.weight) for j in judged] == [
        (REACTION, 2),
        (REACTION, 2),
        (None, None),
    ]


@dataclasses.dataclass(frozen=True)
class Item:
    title: str
    role: str | None = REACTION
    weight: int | None = 2
    published_on: date | None = date(2026, 5, 20)
    level: str = EXACT


def _titles(items: Sequence[Item]) -> list[str]:
    return [i.title for i in pick_shown(items)]


def test_shows_at_most_three_results_first_then_by_weight() -> None:
    items = [
        Item("blog neu", weight=1, published_on=date(2026, 5, 30)),
        Item("zdf", weight=3, published_on=date(2026, 5, 10)),
        Item("lokal", weight=2, published_on=date(2026, 5, 25)),
        Item("beschluss", role=RESULT, weight=2, published_on=date(2026, 4, 1)),
        Item("verbaende", weight=2, published_on=date(2026, 5, 1)),
    ]

    # Picked: the result, zdf (weight 3), then the newer weight-2 item;
    # shown newest first
    assert _titles(items) == ["lokal", "zdf", "beschluss"]
    assert len(pick_shown(items)) == SHOWN_MAX


def test_previews_only_when_nothing_else_is_there() -> None:
    preview = Item("steht an", role=PREVIEW, weight=3)

    assert _titles([preview, Item("kritik", weight=1)]) == ["kritik"]
    assert _titles([preview]) == ["steht an"]


def test_the_same_story_from_two_sites_is_shown_once() -> None:
    items = [
        Item("Rat stoppt Pavillons | Sächsische", weight=3),
        Item("Rat stoppt Pavillons - Dresdner Neueste Nachrichten", weight=2),
        Item("Händler sind erleichtert", weight=2),
    ]

    assert _titles(items) == [
        "Rat stoppt Pavillons | Sächsische",
        "Händler sind erleichtert",
    ]


def test_background_only_when_no_specific_item() -> None:
    background = Item("thema", level=BACKGROUND, published_on=date(2026, 5, 30))
    older = Item("thema alt", level=BACKGROUND, published_on=date(2026, 5, 1))

    assert _titles([older, background]) == ["thema"]
    assert _titles([background, Item("sache")]) == ["sache"]


def test_story_key_drops_the_site_name() -> None:
    assert story_key("Kita zu: Eltern wütend | mdr.de") == story_key(
        "Kita zu: Eltern wütend - AfD-Fraktion im Bundestag"
    )
    assert story_key("Kita zu") != story_key("Kita auf")

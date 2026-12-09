"""News and statements about one action, for Mein Impact.

Searches up a ladder and stops at the first rung that finds something:
1. `exact`: the concrete matter in the words the press would use (the
   measure, facility or place), never "Petition", platform names or paper
   numbers: those found next to nothing in the first dry run.
2. `issue`: the same matter, phrased differently or one place wider.
3. `background`: the overarching topic, at most one item, shown as
   background only.

Every hit is judged by Mistral against the action's facts. On the first
two rungs a hit counts if it is about the action or the concrete matter
it targets (e.g. the planned cut itself); the same topic elsewhere does
not count. "Nothing found" is a valid result: the app says so instead of
padding with general news.

Social media is excluded for now, as are action platforms and search
engine entity pages: they crowded out the press in the first dry run.

Freshness (#30): each rung has a maximum age (`MAX_AGE_DAYS`). It narrows
Tavily's `start_date`, and since Tavily treats that as a hint, hits are
also filtered by their published date here, newest first. The same rule
applies again when stored items are served (`is_fresh`), so an item that
was current when found ages out later. Undated hits count as found on the
day of the search: they may stay on the specific rungs while that day is
within the window, but never as background, which must be current.

Outcome: once an action has ended (its deadline or meeting day is past),
one extra `outcome` search looks for what came of it (decided, rejected,
handed over, answered), from a few days before that day on. It runs
before the ladder and never stops it.

What is shown (`pick_shown`): users want to know what came of the action,
what people said about it and what happened since. The judge labels each
relevant hit with a role (result, development, reaction, preview) and a
weight (how much the source counts). At most `SHOWN_MAX` items are shown:
results first, then the rest by weight and date; previews only when there
is nothing else; the same story from two sites once.
"""

import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from email.utils import parsedate_to_datetime
from typing import Any, Protocol
from urllib.parse import urlparse

import httpx

from meinimpact.infrastructure.ai.mistral_json import JsonCompleter

logger = logging.getLogger(__name__)

OUTCOME = "outcome"
EXACT = "exact"
ISSUE = "issue"
BACKGROUND = "background"
# Search order; `outcome` only for actions that have ended
LEVELS = (OUTCOME, EXACT, ISSUE, BACKGROUND)

# What a relevant hit tells about the action, most wanted first
RESULT = "result"
DEVELOPMENT = "development"
REACTION = "reaction"
PREVIEW = "preview"
ROLES = (RESULT, DEVELOPMENT, REACTION, PREVIEW)
# How much the source counts: 3 major outlet, public broadcaster or the
# body itself; 2 regional/local press, parties, associations; 1 blogs,
# guides, SEO and shop sites
WEIGHTS = (1, 2, 3)
# Items stored before roles and weights existed
_UNKNOWN_ROLE_RANK = ROLES.index(REACTION)
_UNKNOWN_WEIGHT = 2

# The most items Mein Impact shows per action
SHOWN_MAX = 3

EXCLUDED_DOMAINS = (
    # Social media (later, as its own source)
    "facebook.com",
    "instagram.com",
    "tiktok.com",
    "linkedin.com",
    "x.com",
    "twitter.com",
    "reddit.com",
    "youtube.com",
    "mastodon.social",
    "threads.com",
    "bsky.app",
    # Action platforms and registries: the action itself, not news on it
    "openpetition.de",
    "openpetition.eu",
    "weact.campact.de",
    "change.org",
    "ratsmonitor.de",
    "ratsinfo.dresden.de",
    "buergerbeteiligung.sachsen.de",
    # Search engine entity pages
    "tavily.com",
)

HIT_KINDS = frozenset({"news", "statement", "social", "action_page", "other"})

_SNIPPET_CHARS = 600
# News can come out a little before an action opens (announcements)
_LEAD_DAYS = 30
# The outcome search starts a little before the end day: reports on a
# vote sometimes come out the evening before (agenda, expected result)
_OUTCOME_LEAD_DAYS = 3
# Without an opening date, the action may have run long before we saw it
_UNKNOWN_START_DAYS = 180

# The oldest item each rung may search for and show, in days before today.
MAX_AGE_DAYS = {
    # What came of it stays news as long as the exact matter does
    OUTCOME: 180,
    # The outcome of the action itself (vote, answer, decision) stays news
    # for a typical petition or council cycle; last year's items do not.
    EXACT: 180,
    # The same matter phrased more widely: older items are mostly about
    # an earlier round of it.
    ISSUE: 90,
    # Context only: worth showing while it is current, else it reads as
    # the stale news testers reported.
    BACKGROUND: 30,
}


def rung_since(level: str, action_since: date, today: date) -> date:
    """The earliest publication day a rung searches for: never before the
    action could have started, never older than the rung's max age."""
    return max(action_since, today - timedelta(days=MAX_AGE_DAYS[level]))


def is_fresh(
    level: str, published_on: date | None, found_on: date, today: date
) -> bool:
    """Whether an item may be shown today. A dated item counts by its
    publication day; an undated one by the day it was found, and never on
    the background rung."""
    cutoff = today - timedelta(days=MAX_AGE_DAYS[level])
    if published_on is not None:
        return published_on >= cutoff
    return level != BACKGROUND and found_on >= cutoff


def parse_published(value: str | None) -> date | None:
    """Tavily dates come as RFC 2822 ("Fri, 04 Sep 2026 15:04:45 GMT"),
    sometimes ISO; anything else is unknown."""
    if not value:
        return None
    try:
        return parsedate_to_datetime(value).date()
    except TypeError, ValueError:
        pass
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def search_since(opens_on: date | None, first_seen: date) -> date:
    """The earliest day a hit can be about the action."""
    if opens_on is not None:
        return opens_on - timedelta(days=_LEAD_DAYS)
    return first_seen - timedelta(days=_UNKNOWN_START_DAYS)


def ended_on(closes_on: date | None, today: date) -> date | None:
    """The day the action ended (deadline or meeting day), once it is past;
    None while it is open or without a known end."""
    if closes_on is not None and closes_on < today:
        return closes_on
    return None


@dataclass(frozen=True, slots=True)
class ImpactSubject:
    """The facts of one action the ladder searches for."""

    kind: str
    title: str
    summary: str
    organizer: str | None
    locality: str | None
    source_url: str
    # Hits published before this day cannot be about the action
    since: date
    # Set once the action has ended: then the outcome is searched too
    ended_on: date | None = None


@dataclass(frozen=True, slots=True)
class SearchHit:
    title: str
    url: str
    content: str
    published_date: str | None = None


@dataclass(frozen=True, slots=True)
class JudgedHit:
    hit: SearchHit
    relevant: bool
    kind: str
    reason: str
    # ROLES; None for hits judged not relevant
    role: str | None = None
    # WEIGHTS; None for hits judged not relevant
    weight: int | None = None


@dataclass(frozen=True, slots=True)
class Rung:
    level: str
    query: str
    hits: tuple[JudgedHit, ...]

    @property
    def relevant(self) -> tuple[JudgedHit, ...]:
        return tuple(h for h in self.hits if h.relevant)


@dataclass(frozen=True, slots=True)
class FoundItem:
    """A relevant hit with the rung that found it, as `pick_shown` needs."""

    level: str
    judged: JudgedHit

    @property
    def hit(self) -> SearchHit:
        return self.judged.hit

    @property
    def title(self) -> str:
        return self.judged.hit.title

    @property
    def role(self) -> str | None:
        return self.judged.role

    @property
    def weight(self) -> int | None:
        return self.judged.weight

    @property
    def published_on(self) -> date | None:
        return parse_published(self.judged.hit.published_date)


@dataclass(frozen=True, slots=True)
class LadderResult:
    queries: dict[str, str]
    rungs: tuple[Rung, ...]

    @property
    def items(self) -> tuple[FoundItem, ...]:
        """What Mein Impact would show from this run alone."""
        return pick_shown(
            [
                FoundItem(level=rung.level, judged=judged)
                for rung in self.rungs
                for judged in rung.relevant
            ]
        )


class Showable(Protocol):
    @property
    def level(self) -> str: ...
    @property
    def title(self) -> str: ...
    @property
    def role(self) -> str | None: ...
    @property
    def weight(self) -> int | None: ...
    @property
    def published_on(self) -> date | None: ...


def pick_shown[ShowableT: Showable](
    items: Sequence[ShowableT],
) -> tuple[ShowableT, ...]:
    """At most `SHOWN_MAX` specific items, newest first: results first,
    then the rest by weight and date; previews only when nothing else is
    there; one item per story. Without specific items, the newest
    background item alone. Freshness is the caller's job."""
    specific = [i for i in items if i.level != BACKGROUND]
    if not specific:
        background = sorted(items, key=_newest_first)
        return tuple(background[:1])
    if any(i.role != PREVIEW for i in specific):
        specific = [i for i in specific if i.role != PREVIEW]
    ranked = sorted(specific, key=_priority)
    picked: list[ShowableT] = []
    stories: set[str] = set()
    for item in ranked:
        story = story_key(item.title)
        if story in stories:
            continue
        stories.add(story)
        picked.append(item)
        if len(picked) == SHOWN_MAX:
            break
    return tuple(sorted(picked, key=_newest_first))


def _role_rank(role: str | None) -> int:
    return ROLES.index(role) if role in ROLES else _UNKNOWN_ROLE_RANK


def _newest_first(item: Showable) -> tuple[int]:
    return (-(item.published_on or date.min).toordinal(),)


def _priority(item: Showable) -> tuple[int, int, int]:
    return (
        _role_rank(item.role),
        -(item.weight or _UNKNOWN_WEIGHT),
        -(item.published_on or date.min).toordinal(),
    )


# "Title | Site", "Title - Site name" and similar suffixes; the separator
# is a pipe, hyphen, en dash or em dash with spaces around it. The site
# name may itself hold a hyphen ("AfD-Fraktion").
# Hyphen last, so the character class reads it literally
_DASHES = "|\N{EN DASH}\N{EM DASH}-"
_SEPARATOR = rf"\s[{_DASHES}]\s"
_SITE_SUFFIX = re.compile(rf"{_SEPARATOR}(?:(?!{_SEPARATOR}).){{1,40}}$")


def story_key(title: str) -> str:
    """Two hits with the same key are the same story (same headline on two
    sites, or one page under two URLs)."""
    text = title.strip()
    text = _SITE_SUFFIX.sub("", text)
    return re.sub(r"\W+", " ", text.casefold()).strip()[:60]


class WebSearch(Protocol):
    async def search(
        self, query: str, *, since: date, exclude_domains: Sequence[str]
    ) -> list[SearchHit]:
        """Hits for `query` published on or after `since`; [] on errors."""
        ...


class TavilySearch:
    """Tavily web search, restricted to German results after a date."""

    _URL = "https://api.tavily.com/search"

    def __init__(
        self,
        api_key: str,
        *,
        max_results: int = 8,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._api_key = api_key
        self._max_results = max_results
        self._client = client or httpx.AsyncClient(timeout=30.0)
        # A basic search costs one credit when Tavily answers it
        self.credits = 0

    async def aclose(self) -> None:
        await self._client.aclose()

    async def search(
        self, query: str, *, since: date, exclude_domains: Sequence[str]
    ) -> list[SearchHit]:
        payload: dict[str, object] = {
            "query": query,
            "topic": "general",
            "search_depth": "basic",
            "country": "germany",
            "max_results": self._max_results,
            "start_date": since.isoformat(),
            "include_published_date": True,
        }
        if exclude_domains:
            payload["exclude_domains"] = list(exclude_domains)
        try:
            response = await self._client.post(
                self._URL,
                headers={"Authorization": f"Bearer {self._api_key}"},
                json=payload,
            )
            response.raise_for_status()
            self.credits += 1
            results = response.json().get("results") or []
        except Exception as error:
            logger.warning("Tavily search failed for %r: %s", query[:60], error)
            return []
        return [
            SearchHit(
                title=str(r.get("title") or ""),
                url=str(r.get("url") or ""),
                content=str(r.get("content") or ""),
                published_date=r.get("published_date") or None,
            )
            for r in results
            if r.get("url")
        ]


class NewsLadder:
    def __init__(self, completer: JsonCompleter, search: WebSearch) -> None:
        self._completer = completer
        self._search = search

    async def run(
        self,
        subject: ImpactSubject,
        *,
        exhaustive: bool = False,
        today: date | None = None,
    ) -> LadderResult:
        """Searches the outcome of an ended action, then climbs the ladder.
        `exhaustive` searches every rung even after a find, to measure each
        rung (dry runs)."""
        today = today or datetime.now(UTC).date()
        queries = await self.plan_queries(subject)
        exclude = _excluded_domains(subject)
        rungs: list[Rung] = []
        for level in LEVELS:
            query = queries.get(level, "")
            if not query:
                continue
            since = rung_since(level, subject.since, today)
            if level == OUTCOME and subject.ended_on is not None:
                since = max(
                    since, subject.ended_on - timedelta(days=_OUTCOME_LEAD_DAYS)
                )
            found = await self._search.search(
                query, since=since, exclude_domains=exclude
            )
            hits = recent_first(level, found, since=since, today=today)
            judged = await self.judge(subject, level, hits) if hits else ()
            rungs.append(Rung(level=level, query=query, hits=judged))
            if (
                not exhaustive
                and level not in (OUTCOME, BACKGROUND)
                and rungs[-1].relevant
            ):
                break
        return LadderResult(queries=queries, rungs=tuple(rungs))

    async def plan_queries(self, subject: ImpactSubject) -> dict[str, str]:
        answer = await self._completer.complete_json(_query_prompt(subject))
        queries = {
            level: " ".join(str(answer.get(level) or "").split()) for level in LEVELS
        }
        if subject.ended_on is None:
            queries[OUTCOME] = ""
        return queries

    async def judge(
        self, subject: ImpactSubject, level: str, hits: Sequence[SearchHit]
    ) -> tuple[JudgedHit, ...]:
        answer = await self._completer.complete_json(
            _judge_prompt(subject, level, hits)
        )
        return parse_judgments(answer, hits)


def recent_first(
    level: str, hits: Sequence[SearchHit], *, since: date, today: date
) -> list[SearchHit]:
    """The hits published on or after `since` and fresh by `is_fresh`,
    newest first, undated ones last. Tavily's own date filter is a hint."""
    kept = []
    for hit in hits:
        published = parse_published(hit.published_date)
        if published is not None and published < since:
            continue
        if is_fresh(level, published, today, today):
            kept.append((published, hit))
    kept.sort(key=lambda pair: pair[0] or date.min, reverse=True)
    return [hit for _, hit in kept]


class CappedSearch:
    """Wraps a search and stops calling it after `limit` searches; later
    ones find nothing. For dry runs with a hard cost cap."""

    def __init__(self, search: WebSearch, limit: int) -> None:
        self._search = search
        self.limit = limit
        self.used = 0

    async def search(
        self, query: str, *, since: date, exclude_domains: Sequence[str]
    ) -> list[SearchHit]:
        if self.used >= self.limit:
            logger.warning("Search cap of %d reached, skipping %r", self.limit, query)
            return []
        self.used += 1
        return await self._search.search(
            query, since=since, exclude_domains=exclude_domains
        )


def parse_judgments(
    answer: dict[str, Any], hits: Sequence[SearchHit]
) -> tuple[JudgedHit, ...]:
    """One verdict per hit; a hit the model skipped or garbled counts as
    not relevant."""
    verdicts: dict[int, dict[str, Any]] = {}
    for item in answer.get("results") or []:
        if isinstance(item, dict) and isinstance(item.get("i"), int):
            verdicts.setdefault(item["i"], item)
    judged = []
    for index, hit in enumerate(hits):
        verdict = verdicts.get(index, {})
        kind = verdict.get("kind")
        kind = kind if kind in HIT_KINDS else "other"
        # The action's own page is never news about it
        relevant = verdict.get("relevant") is True and kind != "action_page"
        role = verdict.get("role")
        weight = verdict.get("weight")
        judged.append(
            JudgedHit(
                hit=hit,
                relevant=relevant,
                kind=kind,
                reason=str(verdict.get("reason") or ""),
                role=(role if role in ROLES else REACTION) if relevant else None,
                weight=(
                    (
                        weight
                        if type(weight) is int and weight in WEIGHTS
                        else _UNKNOWN_WEIGHT
                    )
                    if relevant
                    else None
                ),
            )
        )
    return tuple(judged)


def _excluded_domains(subject: ImpactSubject) -> list[str]:
    # The action's own site is not news about it
    host = (urlparse(subject.source_url).hostname or "").removeprefix("www.")
    return [*EXCLUDED_DOMAINS, *([host] if host not in EXCLUDED_DOMAINS else [])]


def _facts(subject: ImpactSubject) -> str:
    return "\n".join(
        f"{label}: {value}"
        for label, value in (
            ("Art", subject.kind),
            ("Titel", subject.title),
            ("Beschreibung", subject.summary),
            ("Gremium/Organisator", subject.organizer),
            ("Ort", subject.locality),
            ("Link", subject.source_url),
            (
                "Abgeschlossen am",
                subject.ended_on.isoformat() if subject.ended_on else None,
            ),
        )
        if value
    )


def _query_prompt(subject: ImpactSubject) -> str:
    outcome = (
        """- "outcome": was aus der Sache geworden ist, so wie eine Zeitung
  über das Ergebnis schreiben würde: Gegenstand plus Ort und ein
  Ergebniswort wie beschlossen, abgelehnt, Stadtrat stimmt, übergeben,
  Antwort (z. B. "Stadtrat beschließt Radweg Königsbrücker Straße").
"""
        if subject.ended_on is not None
        else ""
    )
    keys = '"outcome": "...", ' if subject.ended_on is not None else ""
    return f"""Du suchst Presseberichte und Stellungnahmen zu einer
Beteiligungsmöglichkeit (Petition, Ratsvorlage, Bürgerbeteiligung).

{_facts(subject)}

Schreibe kurze deutsche Suchanfragen (je 3 bis 7 Wörter, keine
Anführungszeichen, keine Operatoren), so formuliert, wie eine Zeitung
darüber schreiben würde. Nie Wörter wie Petition, Konsultation, Vorlage,
Beteiligung, keine Plattformnamen, keine Nummern.
{outcome}- "exact": die konkrete Sache: Gegenstand plus Ort, Einrichtung oder
  Gesetz (z. B. "Imbisspavillons Prager Straße Dresden", "Kita
  Tännichtweg Hellerau Schließung", "Wohngeld Kürzung Bundesregierung").
- "issue": dieselbe konkrete Sache, anders formuliert: andere Begriffe
  oder der nächstgrößere Ort (Stadtteil statt Straße, Stadt statt
  Stadtteil).
- "background": das übergeordnete Thema auf der passenden Ebene (Stadt,
  Land, Bund oder EU), ohne Details dieser Sache (z. B. "Innenstadt
  Gastronomie Dresden").

Antworte nur mit JSON: {{{keys}"exact": "...", "issue": "...", "background": "..."}}"""


_ABOUT_THIS = (
    "relevant = true, wenn der Treffer genau diese Sache behandelt: die "
    "Petition, Vorlage oder Beteiligung selbst ODER das konkrete Vorhaben, "
    "die Maßnahme, das Gesetz, die Einrichtung oder den Ort, um die es "
    "geht (z. B. die geplante Kürzung selbst, die Kita, die Straße). Er "
    "muss die Petition nicht nennen. Reaktionen auf genau diese Sache "
    "zählen auch: Stellungnahmen von Parteien, Verbänden oder Betroffenen, "
    "Proteste, Kundgebungen, Kommentare, wenn sie sich auf dieses Vorhaben "
    "beziehen (z. B. eine Kundgebung gegen genau diese Schließungen). "
    "Dasselbe Thema bei einer anderen Maßnahme oder an einem anderen Ort "
    "ist NICHT relevant."
)
_LEVEL_RULES = {
    OUTCOME: _ABOUT_THIS,
    EXACT: _ABOUT_THIS,
    ISSUE: _ABOUT_THIS,
    BACKGROUND: (
        "relevant = true nur für aktuelle Berichterstattung oder "
        "Stellungnahmen (Presse, Politik, Verwaltung, Verbände) zum "
        "übergeordneten Thema auf derselben Ebene (Stadt, Land, Bund oder "
        "EU). Ratgeber, Lexikon-, Statistik- oder Infoseiten ohne aktuellen "
        "Anlass sind NICHT relevant."
    ),
}


def _judge_prompt(subject: ImpactSubject, level: str, hits: Sequence[SearchHit]) -> str:
    listing = "\n\n".join(
        f"[{i}] {hit.title}\nURL: {hit.url}\n"
        f"Datum: {hit.published_date or 'unbekannt'}\n"
        f"Auszug: {hit.content[:_SNIPPET_CHARS]}"
        for i, hit in enumerate(hits)
    )
    return f"""Du prüfst Suchtreffer für eine neutrale Civic-Tech-App.
Nutzerinnen haben bei dieser Sache mitgemacht und wollen wissen, was
daraus geworden ist und was darüber berichtet oder gesagt wurde.

Die Sache:
{_facts(subject)}

Regel: {_LEVEL_RULES[level]}
Seiten von Petitionsplattformen,
Ratsinformationssystemen oder Beteiligungsportalen sind kind
"action_page" und nicht relevant. Im Zweifel nicht relevant.

kind: "news" (Presse, Medien), "statement" (Politik, Verwaltung,
Parteien, Verbände äußern sich), "social" (Social-Media-Beitrag),
"action_page", "other".

Für relevante Treffer zusätzlich:
role: was der Treffer über die Sache sagt.
- "result": was entschieden wurde oder herausgekommen ist (Beschluss,
  Ablehnung, Abstimmung, Übergabe, Antwort, Ergebnis).
- "development": ein neuer Schritt seitdem (Verschiebung, Klage,
  Umsetzung, Baustart, neue Pläne, neue Zahlen).
- "reaction": was Menschen, Parteien, Verbände oder Betroffene dazu
  sagen oder tun (Kritik, Lob, Protest, Kommentar).
- "preview": Ankündigung oder Bericht vor der Entscheidung (steht an,
  soll beraten werden, Tagesordnung).
weight: wie viel die Quelle zählt.
- 3: große Zeitung, öffentlich-rechtlicher Sender, Nachrichtenagentur
  oder das zuständige Gremium bzw. die Verwaltung selbst.
- 2: Regional- und Lokalpresse, Stadtteilmedien, Parteien, Verbände,
  Initiativen.
- 1: Blogs, Ratgeber-, Finanz- oder Verbraucherportale, Firmenseiten,
  Seiten, die nur Inhalte anderer zusammenfassen.

Treffer:
{listing}

Antworte nur mit JSON:
{{"results": [{{"i": 0, "relevant": true, "kind": "news", "role": "result",
"weight": 2, "reason": "..."}}]}}
Ein Eintrag pro Treffer, reason ist ein kurzer Satz. role und weight nur
bei relevanten Treffern."""

"""innn.it: petitions, and Bürgerbegehren, Volksbegehren, Einwohneranträge.

Reads the JSON API behind innn.it's own pages (no key; its robots.txt is
the app's HTML page, which our client reads as allow-all).

Initiatives name their place and level (locality, Kreis or Land), so they
map onto the covered places. Signatures are collected on paper: the page
offers the list to print. innn.it leaves old initiatives "active" for
years (2021 Klimaentscheide still are), so only those created within
`MAX_AGE` count.

Petitions name no place, only whom they address. They are listed as
nationwide like openPetition's Bund page; the enrichment scopes each to a
covered place from its text or drops it. Most have a handful of
signatures, so only recent ones past `MIN_SIGNATURES` are read.
"""

import json
import re
from collections.abc import Callable, Mapping
from datetime import datetime, timedelta
from typing import Any
from urllib.parse import quote

from bs4 import BeautifulSoup

from meinimpact.infrastructure.listings.http import PoliteHttpClient
from meinimpact.infrastructure.listings.model import (
    ActionKind,
    Listing,
    ListingStatus,
    Support,
)
from meinimpact.infrastructure.listings.parsing import clean_text, text_of

SOURCE_ID = "innnit"
BASE_URL = "https://innn.it"
LIST_URL = BASE_URL + "/api/v2/posts/initiatives"
MAX_AGE = timedelta(days=365)
PETITION_MAX_AGE = timedelta(days=90)
MIN_SIGNATURES = 500
# innn.it's levels: Gemeinde/Stadt, Kreis, Land
LEVELS = ("locality", "level2", "level1")
TYPE_LABELS: Mapping[str, str] = {
    "buergerbegehren": "Bürgerbegehren",
    "volksbegehren": "Volksbegehren",
    "volksinitiative": "Volksinitiative",
    "einwohnerinnen-antrag": "Einwohnerantrag",
}
_NEXT_DATA = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)

# (innn.it level, place name) -> covered place key, or None outside coverage
RegionFor = Callable[[str, str], str | None]


def parse_initiatives(
    payload: Mapping[str, Any],
    *,
    region_for: RegionFor,
    observed_at: datetime,
    max_age: timedelta = MAX_AGE,
) -> list[Listing]:
    """The page's initiatives that are still collecting, with their place."""
    listings = []
    for item in payload.get("data", []):
        listing = _parse_initiative(
            item, region_for=region_for, observed_at=observed_at, max_age=max_age
        )
        if listing is not None:
            listings.append(listing)
    return listings


def _parse_initiative(
    item: Mapping[str, Any],
    *,
    region_for: RegionFor,
    observed_at: datetime,
    max_age: timedelta,
) -> Listing | None:
    slug = str(item.get("name") or "")
    title = clean_text(str(item.get("title") or ""))
    location: Mapping[str, Any] = item.get("location") or {}
    level, place = location.get("level"), clean_text(str(location.get("name") or ""))
    if not slug or not title or level not in LEVELS or not place:
        return None
    if item.get("hidden") or item.get("status") != "publish":
        return None
    created = _datetime(item.get("createdAt"))
    if created is None or observed_at - created > max_age:
        return None
    stage = str(item.get("stage") or "")
    ends = _datetime((item.get("endDates") or {}).get(stage))
    collecting = (item.get("initiativeStatuses") or {}).get(stage) == "active"
    closed = not collecting or (ends is not None and ends < observed_at)
    counter = (item.get("optionalFields") or {}).get("counter")
    count = (item.get("signatureCounts") or {}).get(stage)
    goal = (item.get("signatureTargets") or {}).get(stage)
    summary = clean_text(str(item.get("summary") or ""))
    return Listing(
        source_id=SOURCE_ID,
        external_id=str(item["_id"]),
        url=f"{BASE_URL}/{quote(slug)}",
        title=title,
        kind=ActionKind.PETITION,
        status=ListingStatus.CLOSED if closed else ListingStatus.OPEN,
        region=region_for(level, place),
        observed_at=observed_at,
        locality=place,
        organizer="innn.it",
        summary=summary or None,
        opens_on=created.date(),
        closes_on=ends.date() if ends else None,
        support=Support(
            count=count if counter == "signature" else None,
            goal=goal or None,
        ),
        source_labels=tuple(
            label
            for label in (TYPE_LABELS.get(str(item.get("initiativeType"))),)
            if label
        ),
    )


def parse_petitions(
    payload: Mapping[str, Any],
    *,
    observed_at: datetime,
    max_age: timedelta = PETITION_MAX_AGE,
    min_signatures: int = MIN_SIGNATURES,
) -> list[Listing]:
    """The page's recent petitions with enough signatures."""
    listings = []
    for item in payload.get("data", []):
        slug = str(item.get("name") or "")
        title = clean_text(str(item.get("title") or ""))
        created = _datetime(item.get("createdAt"))
        count = item.get("signatureCount")
        if not slug or not title or created is None:
            continue
        if item.get("hidden") or item.get("status") != "publish":
            continue
        if observed_at - created > max_age or not isinstance(count, int):
            continue
        if count < min_signatures:
            continue
        open_ = item.get("initiativeStatus") == "active" and not item.get("success")
        addressed = _targets(item)
        tag: Mapping[str, Any] = item.get("tag") or {}
        listings.append(
            Listing(
                source_id=SOURCE_ID,
                external_id=str(item["_id"]),
                url=f"{BASE_URL}/{quote(slug)}",
                title=title,
                kind=ActionKind.PETITION,
                status=ListingStatus.OPEN if open_ else ListingStatus.CLOSED,
                region="bund",
                observed_at=observed_at,
                organizer="innn.it",
                summary=f"An: {addressed}" if addressed else None,
                opens_on=created.date(),
                support=Support(count=count, goal=item.get("signatureTarget") or None),
                source_labels=tuple(
                    label for label in (_text(tag.get("title")),) if label
                ),
            )
        )
    return listings


def _targets(item: Mapping[str, Any]) -> str:
    """Whom a petition addresses, as innn.it lists them."""
    names = [
        clean_text(str(target.get("name") or ""))
        for target in item.get("targets") or []
        if isinstance(target, Mapping)
    ]
    return "; ".join(name for name in names if name)


def _text(value: object) -> str:
    return clean_text(str(value)) if value else ""


def parse_page_text(html: str) -> str | None:
    """The initiative's full text, from the data the page embeds."""
    match = _NEXT_DATA.search(html)
    if match is None:
        return None
    try:
        post = json.loads(match.group(1))["props"]["pageProps"]["post"]
    except KeyError, TypeError, ValueError:
        return None
    if not isinstance(post, Mapping):
        return None
    addressed = _targets(post)
    parts = [f"An: {addressed}"] if addressed else []
    parts += [
        text
        for field in ("summary", "content")
        if (raw := post.get(field))
        and (text := text_of(BeautifulSoup(str(raw), "html.parser")))
    ]
    return "\n\n".join(parts) or None


def _datetime(value: object) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None


class InnnitSource:
    """The Bürger- and Volksbegehren."""

    def __init__(
        self,
        http: PoliteHttpClient,
        region_for: RegionFor,
        *,
        page_size: int = 100,
        max_pages: int = 5,
    ) -> None:
        self._http = http
        self._region_for = region_for
        self._page_size = page_size
        self._max_pages = max_pages

    @property
    def source_id(self) -> str:
        return SOURCE_ID

    @property
    def name(self) -> str:
        return f"{SOURCE_ID}:begehren"

    async def fetch(self, *, observed_at: datetime) -> list[Listing]:
        listings: list[Listing] = []
        for page in range(self._max_pages):
            response = await self._http.get(
                LIST_URL,
                params={
                    "type": "initiative",
                    "limit": self._page_size,
                    "offset": page * self._page_size,
                },
            )
            payload = response.json()
            listings.extend(
                parse_initiatives(
                    payload, region_for=self._region_for, observed_at=observed_at
                )
            )
            total = int((payload.get("meta") or {}).get("totalCount") or 0)
            if (page + 1) * self._page_size >= total:
                break
        return listings


class InnnitPetitionSource:
    """Recent petitions with enough signatures. The API is not sorted, so
    every page is read and filtered here."""

    def __init__(
        self, http: PoliteHttpClient, *, page_size: int = 500, max_pages: int = 10
    ) -> None:
        self._http = http
        self._page_size = page_size
        self._max_pages = max_pages

    @property
    def source_id(self) -> str:
        return SOURCE_ID

    @property
    def name(self) -> str:
        return f"{SOURCE_ID}:petitionen"

    async def fetch(self, *, observed_at: datetime) -> list[Listing]:
        listings: list[Listing] = []
        for page in range(self._max_pages):
            response = await self._http.get(
                LIST_URL,
                params={
                    "type": "petition",
                    "limit": self._page_size,
                    "offset": page * self._page_size,
                },
            )
            payload = response.json()
            listings.extend(parse_petitions(payload, observed_at=observed_at))
            total = int((payload.get("meta") or {}).get("totalCount") or 0)
            if (page + 1) * self._page_size >= total:
                break
        return listings


class InnnitDetailReader:
    def __init__(self, http: PoliteHttpClient) -> None:
        self._http = http

    async def read(self, listing: Listing) -> str | None:
        return parse_page_text((await self._http.get(listing.url)).text)

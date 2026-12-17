"""European Citizens' Initiatives (ECI) currently collecting signatures.

Reads the open JSON API behind the Commission's ECI register: one list
call for the ongoing initiatives, then one detail call each for the
deadline and the objectives. Signing needs no account (name, address and
date of birth, or eID). An initiative with a million signatures from at
least seven member states must be answered by the Commission.
"""

from collections.abc import Mapping
from datetime import date, datetime
from typing import Any

from bs4 import BeautifulSoup

from meinimpact.infrastructure.listings.http import PoliteHttpClient
from meinimpact.infrastructure.listings.model import (
    ActionKind,
    Listing,
    ListingStatus,
    Support,
)
from meinimpact.infrastructure.listings.parsing import clean_text, text_of

SOURCE_ID = "eu-citizens-initiative"
_API = "https://register.eci.ec.europa.eu/core/api/register"
LIST_URL = _API + "/search/ONGOING/DE/0/{limit}"
DETAIL_URL = _API + "/details/{year}/{number}"
# Where people browse the open initiatives themselves
PUBLIC_URL = "https://citizens-initiative.europa.eu/find-initiative_de"
# What an initiative needs before the Commission must answer it
SIGNATURE_GOAL = 1_000_000
_DATE_FORMAT = "%d/%m/%Y"


def parse_list(payload: Mapping[str, Any]) -> list[tuple[str, str]]:
    """(year, number) of every ongoing initiative, in register order."""
    return [
        (str(entry["year"]), str(entry["number"]))
        for entry in payload.get("entries", [])
        if entry.get("status") == "ONGOING"
    ]


def parse_initiative(
    payload: Mapping[str, Any], *, year: str, number: str, observed_at: datetime
) -> Listing | None:
    """One initiative from its detail record; None without a usable title
    or signing link."""
    version = _german_version(payload)
    if version is None:
        return None
    title = clean_text(str(version.get("title") or ""))
    link = version.get("supportLink")
    if not title or not link:
        return None
    deadline = _date(payload.get("deadline"))
    closed = payload.get("status") != "ONGOING" or (
        deadline is not None and deadline < observed_at.date()
    )
    objectives = _html_text(version.get("objectives"))
    report: Mapping[str, Any] = payload.get("sosReport") or {}
    return Listing(
        source_id=SOURCE_ID,
        external_id=f"{year}/{number}",
        url=str(link),
        title=title,
        kind=ActionKind.PETITION,
        status=ListingStatus.CLOSED if closed else ListingStatus.OPEN,
        region="eu",
        observed_at=observed_at,
        organizer="Europäische Bürgerinitiative",
        summary=objectives,
        opens_on=_date(payload.get("startCollectionDate")),
        closes_on=deadline,
        support=Support(count=report.get("totalSignatures"), goal=SIGNATURE_GOAL),
    )


def parse_initiative_text(payload: Mapping[str, Any]) -> str | None:
    """Objectives and the longer annex, German where the organisers
    translated them, else the original language."""
    version = _german_version(payload)
    if version is None:
        return None
    parts = [
        text
        for field in ("objectives", "annexText")
        if (text := _html_text(version.get(field)))
    ]
    return "\n\n".join(parts) or None


def _german_version(payload: Mapping[str, Any]) -> Mapping[str, Any] | None:
    versions: list[Mapping[str, Any]] = payload.get("linguisticVersions") or []
    for wanted in (
        lambda v: v.get("languageCode") == "DE",
        lambda v: bool(v.get("original")),
    ):
        for version in versions:
            if wanted(version):
                return version
    return versions[0] if versions else None


def _html_text(value: object) -> str | None:
    if not value:
        return None
    return text_of(BeautifulSoup(str(value), "html.parser")) or None


def _date(value: object) -> date | None:
    if not value:
        return None
    try:
        return datetime.strptime(str(value), _DATE_FORMAT).date()
    except ValueError:
        return None


class EuCitizensInitiativeSource:
    def __init__(self, http: PoliteHttpClient, *, limit: int = 50) -> None:
        self._http = http
        self._limit = limit

    @property
    def source_id(self) -> str:
        return SOURCE_ID

    @property
    def name(self) -> str:
        return SOURCE_ID

    async def fetch(self, *, observed_at: datetime) -> list[Listing]:
        index = await self._http.get(LIST_URL.format(limit=self._limit))
        listings: list[Listing] = []
        for year, number in parse_list(index.json()):
            detail = await self._http.get(DETAIL_URL.format(year=year, number=number))
            listing = parse_initiative(
                detail.json(), year=year, number=number, observed_at=observed_at
            )
            if listing is not None:
                listings.append(listing)
        return listings


class EuCitizensInitiativeDetailReader:
    def __init__(self, http: PoliteHttpClient) -> None:
        self._http = http

    async def read(self, listing: Listing) -> str | None:
        year, number = listing.external_id.split("/", 1)
        response = await self._http.get(DETAIL_URL.format(year=year, number=number))
        return parse_initiative_text(response.json())

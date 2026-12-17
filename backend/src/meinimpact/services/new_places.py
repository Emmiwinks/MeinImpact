"""New places: which Kreise people asked for that have no place file yet.

When the app looks up a PLZ whose Kreis has no local coverage, the Kreis
is counted in `place_requests` (no PLZ, no user). The claude.ai cloud task
"Neuer Ort" reads GET /v1/places/requested once a day, runs the add-city
skill for the first few and opens a PR; whether a place goes live is
decided there. A Kreis drops off the list as soon as its place file exists,
draft or live, so the task never builds it twice.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime
from functools import cache
from zoneinfo import ZoneInfo

from meinimpact import places as covered
from meinimpact.infrastructure.geo.places import PlaceIndex
from meinimpact.infrastructure.geo.plz import PlzIndex

_BERLIN = ZoneInfo("Europe/Berlin")


@dataclass(frozen=True, slots=True)
class MissingPlace:
    kreis: str
    name: str


def today() -> date:
    return datetime.now(_BERLIN).date()


@cache
def _place_index() -> PlaceIndex:
    return PlaceIndex.load(PlzIndex.load())


def kreis_name(kreis: str) -> str:
    return _place_index().kreis_name(kreis) or kreis


def missing_places(
    requested: Iterable[str],
    limit: int,
    places: Iterable[covered.Place] = covered.ALL,
) -> list[MissingPlace]:
    """The first `limit` requested Kreise, in the given order, that no
    place file covers yet."""
    built = {place.ags for place in places}
    missing = [kreis for kreis in requested if kreis not in built]
    return [MissingPlace(kreis, kreis_name(kreis)) for kreis in missing[:limit]]

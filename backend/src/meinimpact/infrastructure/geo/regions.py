"""Which covered place a matter belongs to, from where it is felt.

Enrichment only describes the matter (a town, a whole Land, Germany ...,
and the names the text gives); this module decides from the place files and
the synced place table whether the app covers that. The model is never
shown the list of covered places: asked to pick from it, it squeezed
whatever the list lacks into the nearest option (a barracks in Aachen
became "bund", a petition to the Bavarian parliament "sachsen").
"""

from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum

from meinimpact import places as covered
from meinimpact.infrastructure.geo.places import PlaceIndex
from meinimpact.infrastructure.geo.plz import PlzIndex


class Felt(StrEnum):
    """How wide the consequences of a matter reach."""

    TOWN = "gemeinde"
    KREIS = "kreis"
    AREA = "gegend"  # several municipalities or Kreise: a railway, a forest
    LAND = "land"
    GERMANY = "deutschland"
    EU = "eu"
    ABROAD = "ausland"


_LOCAL = (Felt.TOWN, Felt.KREIS, Felt.AREA)


@dataclass(frozen=True, slots=True)
class Whereabouts:
    """Enrichment's reading of where a matter is felt. An unknown answer
    leaves `felt` None, which no covered place matches."""

    felt: Felt | None
    land: str = ""
    place: str = ""

    def __str__(self) -> str:
        names = ", ".join(name for name in (self.place, self.land) if name)
        return f"{self.felt or '?'}" + (f": {names}" if names else "")


class RegionFinder:
    """Looks places up by name. The place table only answers for a name
    that is unambiguous where it is looked up (two Brühls: none). It loads
    on first use: a Land or the Bund needs none of it."""

    def __init__(
        self,
        places: Iterable[covered.Place] = covered.ALL,
        index: PlaceIndex | None = None,
    ) -> None:
        known = tuple(places)
        self._lands = {p.name: p for p in known if p.level is covered.Level.LAND}
        self._by_ags = {p.ags: p.key for p in known if len(p.ags) == 5}
        self._towns = {
            (p.name, p.ags[:5]): p.key
            for p in known
            if p.level is covered.Level.KOMMUNE
        }
        self._loaded = index

    @property
    def _index(self) -> PlaceIndex:
        if self._loaded is None:
            self._loaded = PlaceIndex.load(PlzIndex.load())
        return self._loaded

    def land(self, name: str) -> str | None:
        land = self._lands.get(name)
        return land.key if land else None

    def kreis(self, name: str, gebiet: str = "") -> str | None:
        ags = self._index.kreis_named(name)
        return self._by_ags.get(ags) if ags and ags.startswith(gebiet) else None

    def town(self, name: str, gebiet: str = "") -> str | None:
        """A town without a place of its own counts for its covered Kreis."""
        ags = self._index.kreis_of(name, gebiet)
        if ags is None:
            return None
        return self._towns.get((name, ags)) or self._by_ags.get(ags)

    def region_of(self, where: Whereabouts, registry_region: str | None) -> str | None:
        """The covered place's key; None when the matter lies outside."""
        if where.felt is Felt.GERMANY:
            return "bund"
        if where.felt is Felt.EU:
            return "eu"
        if where.felt in _LOCAL:
            # A town's or Kreis's own registry already says where it is
            own = covered.by_key(registry_region) if registry_region else None
            if own and own.depth > covered.Level.LAND.depth:
                return own.key
        if where.felt in (Felt.LAND, Felt.AREA):
            return self.land(where.land)
        if where.felt in (Felt.TOWN, Felt.KREIS):
            land = self._lands.get(where.land)
            if not where.place or (where.land and land is None):
                return None
            gebiet = land.ags if land else ""
            if where.felt is Felt.KREIS:
                return self.kreis(where.place, gebiet)
            return self.town(where.place, gebiet)
        return None

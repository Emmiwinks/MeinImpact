"""Matching where a matter is felt to the covered places."""

import pytest

from meinimpact.infrastructure.geo.regions import Felt, RegionFinder, Whereabouts

_FINDER = RegionFinder()


@pytest.mark.parametrize(
    ("felt", "land", "place", "registry", "expected"),
    [
        (Felt.GERMANY, "", "", "bund", "bund"),
        (Felt.EU, "", "", "bund", "eu"),
        (Felt.ABROAD, "", "", "bund", None),
        # Whole Länder
        (Felt.LAND, "Sachsen", "", "bund", "sachsen"),
        (Felt.LAND, "Bayern", "", "bund", None),
        (Felt.LAND, "", "", "bund", None),
        # One place: covered, inside a covered Kreis, elsewhere
        (Felt.TOWN, "Sachsen", "Dresden", "bund", "dresden"),
        (Felt.TOWN, "", "Dresden", "bund", "dresden"),
        (Felt.TOWN, "Sachsen-Anhalt", "Gräfenhainichen", "bund", "lk-wittenberg"),
        (Felt.KREIS, "Sachsen-Anhalt", "Landkreis Wittenberg", "bund", "lk-wittenberg"),
        (Felt.TOWN, "Nordrhein-Westfalen", "Aachen", "bund", None),
        (Felt.TOWN, "Sachsen", "Leipzig", "sachsen", None),
        (Felt.TOWN, "Bayern", "", "bund", None),
        # Several towns of a covered Land: shown there, ranked by distance
        (Felt.AREA, "Sachsen", "", "sachsen", "sachsen"),
        (Felt.AREA, "Hessen", "", "bund", None),
        # A city's own registry knows where it is
        (Felt.TOWN, "", "", "dresden", "dresden"),
        (Felt.TOWN, "Sachsen-Anhalt", "Kemberg", "lk-wittenberg", "lk-wittenberg"),
        (Felt.LAND, "Sachsen", "", "dresden", "sachsen"),
        (None, "Sachsen", "Dresden", "bund", None),
    ],
)
def test_region_of(
    felt: Felt | None, land: str, place: str, registry: str, expected: str | None
) -> None:
    assert _FINDER.region_of(Whereabouts(felt, land, place), registry) == expected

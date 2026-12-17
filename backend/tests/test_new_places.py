"""New places: counting uncovered Kreise and listing the missing ones."""

from datetime import date

from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from meinimpact import places as covered
from meinimpact.api.dependencies import get_place_request_repository
from meinimpact.core.config import Settings
from meinimpact.infrastructure.demand.postgres_place_request_repository import (
    PostgresPlaceRequestRepository,
)
from meinimpact.main import create_app
from meinimpact.services.new_places import MissingPlace, kreis_name, missing_places

DAY = date(2026, 12, 16)
LATER = date(2026, 12, 17)


class FakeRequests:
    def __init__(self, kreise: list[str]) -> None:
        self.kreise = kreise

    async def most_requested(self) -> list[str]:
        return self.kreise


def test_kreise_with_a_place_file_are_not_missing() -> None:
    # Landkreis Wittenberg has a place file (draft or live), Meißen has none
    lk_wittenberg = covered.by_key("lk-wittenberg")
    assert lk_wittenberg is not None and lk_wittenberg.ags == "15091"

    missing = missing_places(["15091", "14627", "09162"], limit=5)

    assert missing == [
        MissingPlace("14627", "Landkreis Meißen"),
        MissingPlace("09162", kreis_name("09162")),
    ]


def test_the_list_keeps_the_order_and_stops_at_the_limit() -> None:
    assert [m.kreis for m in missing_places(["09162", "14627"], limit=1)] == ["09162"]


def test_kreis_names_come_from_the_place_table() -> None:
    assert kreis_name("15091") == "Landkreis Wittenberg"
    assert kreis_name("99999") == "99999"


def test_the_endpoint_is_public_and_lists_only_kreis_and_name() -> None:
    app = create_app(Settings(jwt_secret="test-secret"))
    fake = FakeRequests(["15091", "14627"])
    app.dependency_overrides[get_place_request_repository] = lambda: fake

    response = TestClient(app).get("/v1/places/requested")  # no token

    assert response.status_code == 200
    assert response.json() == [{"kreis": "14627", "name": "Landkreis Meißen"}]
    assert response.headers["Cache-Control"] == "no-store"


async def test_most_asked_for_comes_first(db_session: AsyncSession) -> None:
    requests = PostgresPlaceRequestRepository(db_session)
    await requests.record("14627", DAY)
    await requests.record("09162", LATER)
    await requests.record("09162", LATER)
    await requests.record("15091", LATER)

    assert await requests.most_requested() == ["09162", "14627", "15091"]

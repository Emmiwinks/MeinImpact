"""The new-place queue: counting uncovered Kreise and starting the task."""

import json
from datetime import date

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from meinimpact.core.config import Settings
from meinimpact.infrastructure.demand.postgres_place_request_repository import (
    PostgresPlaceRequestRepository,
)
from meinimpact.services import new_places
from meinimpact.services.new_places import kreis_name, start_waiting_places

DAY = date(2026, 12, 16)
URL = "https://api.anthropic.com/v1/claude_code/routines/trig_test/fire"


class FakeQueue:
    def __init__(self, waiting: list[str], sent_today: int = 0) -> None:
        self.queue = list(waiting)
        self.sent_today = sent_today
        self.claimed: list[str] = []
        self.released: list[str] = []

    async def commit(self) -> None:
        return None

    async def waiting(self, limit: int) -> list[str]:
        return [k for k in self.queue if k not in self.claimed][:limit]

    async def sent_on(self, day: date) -> int:
        return self.sent_today

    async def claim(self, kreis: str, day: date) -> bool:
        self.claimed.append(kreis)
        return True

    async def release(self, kreis: str) -> None:
        self.claimed.remove(kreis)
        self.released.append(kreis)


def _settings(per_day: int = 2) -> Settings:
    return Settings(
        new_place_trigger_url=URL,
        new_place_trigger_token="sk-ant-oat01-test",
        new_places_per_day=per_day,
    )


def _http(sent: list[httpx.Request], status: int = 200) -> httpx.AsyncClient:
    def handle(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        return httpx.Response(status, json={"type": "routine_fire"})

    return httpx.AsyncClient(transport=httpx.MockTransport(handle))


async def test_starts_the_most_wanted_kreise_up_to_the_daily_limit() -> None:
    queue = FakeQueue(["14627", "15091", "09162"], sent_today=1)
    sent: list[httpx.Request] = []

    async with _http(sent) as http:
        started = await start_waiting_places(queue, _settings(per_day=2), http)

    assert started == ["14627"]  # one already went out today
    assert len(sent) == 1
    request = sent[0]
    assert str(request.url) == URL
    assert request.headers["Authorization"] == "Bearer sk-ant-oat01-test"
    assert request.headers["anthropic-version"] == "2023-06-01"
    text = json.loads(request.content)["text"]
    assert text == "kreis_ags: 14627\nkreis_name: Landkreis Meißen"


async def test_a_failed_start_puts_the_kreis_back() -> None:
    queue = FakeQueue(["14627"])
    sent: list[httpx.Request] = []

    async with _http(sent, status=429) as http:
        started = await start_waiting_places(queue, _settings(), http)

    assert started == []
    assert queue.released == ["14627"]


async def test_nothing_starts_once_the_day_is_full() -> None:
    queue = FakeQueue(["14627"], sent_today=2)
    sent: list[httpx.Request] = []

    async with _http(sent) as http:
        started = await start_waiting_places(queue, _settings(per_day=2), http)

    assert started == [] and sent == []


def test_kreis_names_come_from_the_place_table() -> None:
    assert kreis_name("15091") == "Landkreis Wittenberg"
    assert kreis_name("99999") == "99999"


def test_unset_trigger_means_count_only() -> None:
    assert not new_places.is_configured(Settings())
    assert new_places.is_configured(_settings())


async def test_queue_counts_claims_once_and_releases(db_session: AsyncSession) -> None:
    queue = PostgresPlaceRequestRepository(db_session)
    await queue.record("09162", DAY)
    await queue.record("09162", DAY)
    await queue.record("14627", DAY)

    assert await queue.waiting(5) == ["09162", "14627"]  # most asked first
    assert await queue.claim("09162", DAY)
    assert not await queue.claim("09162", DAY)  # the other machine loses
    assert await queue.sent_on(DAY) == 1
    assert await queue.waiting(5) == ["14627"]

    await queue.release("09162")
    assert await queue.waiting(5) == ["09162", "14627"]
    rows = {r.kreis: r for r in await queue.all()}
    assert rows["09162"].requests == 2

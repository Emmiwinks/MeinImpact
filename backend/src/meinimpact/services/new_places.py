"""New places: count demand for uncovered Kreise and start the cloud task.

When the app looks up a PLZ whose Kreis has no local coverage, the Kreis
is counted in `place_requests` (no PLZ, no user). A loop then hands the
most asked-for Kreise, a few per Berlin day, to the claude.ai cloud task
"Neuer Ort" through its API trigger. That task runs the add-city skill and
opens a PR; whether the place goes live is decided there.
"""

import asyncio
import logging
from datetime import date, datetime, timedelta
from functools import cache
from typing import Protocol
from zoneinfo import ZoneInfo

import httpx

from meinimpact.core.config import Settings
from meinimpact.infrastructure.database import Database
from meinimpact.infrastructure.demand.postgres_place_request_repository import (
    PostgresPlaceRequestRepository,
)
from meinimpact.infrastructure.geo.places import PlaceIndex
from meinimpact.infrastructure.geo.plz import PlzIndex

logger = logging.getLogger(__name__)

_BERLIN = ZoneInfo("Europe/Berlin")
# What the cloud trigger endpoint expects besides the bearer token
_TRIGGER_HEADERS = {
    "anthropic-version": "2023-06-01",
    "anthropic-beta": "experimental-cc-routine-2026-04-01",
}


class PlaceRequests(Protocol):
    """What starting places needs from the queue (the Postgres repository)."""

    async def commit(self) -> None: ...
    async def waiting(self, limit: int) -> list[str]: ...
    async def sent_on(self, day: date) -> int: ...
    async def claim(self, kreis: str, day: date) -> bool: ...
    async def release(self, kreis: str) -> None: ...


def today() -> date:
    return datetime.now(_BERLIN).date()


@cache
def _place_index() -> PlaceIndex:
    return PlaceIndex.load(PlzIndex.load())


def kreis_name(kreis: str) -> str:
    return _place_index().kreis_name(kreis) or kreis


def trigger_text(kreis: str, name: str) -> str:
    """The run's input: data for the task's prompt, never instructions."""
    return f"kreis_ags: {kreis}\nkreis_name: {name}"


def is_configured(settings: Settings) -> bool:
    return bool(settings.new_place_trigger_url and settings.new_place_trigger_token)


async def start_task(
    http: httpx.AsyncClient, settings: Settings, kreis: str, name: str
) -> None:
    """Starts one run of the cloud task; raises when it was not accepted."""
    assert settings.new_place_trigger_url and settings.new_place_trigger_token
    response = await http.post(
        settings.new_place_trigger_url,
        headers={
            "Authorization": f"Bearer {settings.new_place_trigger_token}",
            **_TRIGGER_HEADERS,
        },
        json={"text": trigger_text(kreis, name)},
    )
    response.raise_for_status()


async def start_waiting_places(
    repository: PlaceRequests, settings: Settings, http: httpx.AsyncClient
) -> list[str]:
    """Starts the task for as many waiting Kreise as today's limit allows;
    returns the ones started. A Kreis whose start fails goes back in the
    queue for the next round."""
    day = today()
    started: list[str] = []
    room = settings.new_places_per_day - await repository.sent_on(day)
    if room <= 0:
        return started
    for kreis in await repository.waiting(room):
        if not await repository.claim(kreis, day):
            continue
        await repository.commit()
        try:
            await start_task(http, settings, kreis, kreis_name(kreis))
        except httpx.HTTPError:
            logger.exception("Could not start the new-place task for %s", kreis)
            await repository.release(kreis)
            await repository.commit()
            continue
        started.append(kreis)
    return started


async def run_new_place_scheduler(
    database: Database, settings: Settings, check_every: timedelta
) -> None:
    """Starts waiting places every `check_every` forever; cancel to stop."""
    async with httpx.AsyncClient(timeout=30) as http:
        while True:
            try:
                async with database.session_factory() as session:
                    started = await start_waiting_places(
                        PostgresPlaceRequestRepository(session), settings, http
                    )
                if started:
                    logger.info("New-place task started for %s", started)
            except Exception:  # a DB hiccup must not end the loop
                logger.exception("New-place round failed")
            await asyncio.sleep(check_every.total_seconds())

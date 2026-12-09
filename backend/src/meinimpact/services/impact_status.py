"""Scheduled OParl read of tracked council decisions (Mein Impact, #31).

A round reads the tracked decision read longest ago, then the next, until
none is due. A decision is read again after `recheck_after` until it is
settled (`postgres_status_repository.SETTLED_AFTER`). No LLM, no budget:
OParl is free, and the polite client spaces the requests.

A failed read is given back (due again next round) and ends the round,
since the cause is usually the server and would fail every read.
"""

import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from meinimpact.infrastructure.council.oparl_outcomes import OParlOutcomeReader
from meinimpact.infrastructure.database import Database
from meinimpact.infrastructure.impact.postgres_status_repository import (
    PostgresImpactStatusRepository,
)
from meinimpact.infrastructure.listings.catalog import OPARL_BODIES
from meinimpact.infrastructure.listings.http import PoliteHttpClient

logger = logging.getLogger(__name__)

_BERLIN = ZoneInfo("Europe/Berlin")


@dataclass
class StatusRoundSummary:
    read: int = 0
    # Papers gone or not public, or of a council no reader knows
    skipped: int = 0
    # "nothing_due" or "error"
    stopped: str = ""


async def run_status_round(
    repository: PostgresImpactStatusRepository,
    readers: Mapping[str, OParlOutcomeReader],
    *,
    recheck_after: timedelta,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> StatusRoundSummary:
    summary = StatusRoundSummary()
    while True:
        moment = now()
        claim = await repository.claim_due(
            now=moment, checked_before=moment - recheck_after
        )
        if claim is None:
            summary.stopped = "nothing_due"
            break
        reader = readers.get(claim.source_id)
        if reader is None:
            summary.skipped += 1
            continue
        try:
            outcome = await reader.read(
                claim.external_id,
                today=moment.astimezone(_BERLIN).date(),
                known=claim.known,
            )
        except Exception:
            logger.exception("OParl read failed for %s", claim.opportunity_id)
            await repository.release(claim)
            summary.stopped = "error"
            break
        if outcome is None:
            summary.skipped += 1
        else:
            await repository.save(claim.opportunity_id, outcome)
            summary.read += 1
        await repository.commit()
    return summary


async def run_configured_status_round(
    database: Database, *, recheck_after: timedelta
) -> StatusRoundSummary:
    """One round over every council in the catalog."""
    async with PoliteHttpClient() as http, database.session_factory() as session:
        readers = {
            body.source_id: OParlOutcomeReader(http, body) for body in OPARL_BODIES
        }
        return await run_status_round(
            PostgresImpactStatusRepository(session),
            readers,
            recheck_after=recheck_after,
        )

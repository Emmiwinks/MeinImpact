"""GET /v1/places/requested: the new-place task's daily reading list.

Public on purpose, so the cloud task needs no key: it lists Kreis keys and
names only, never counts, PLZ or anything about who asked.
"""

from fastapi import APIRouter, Depends, Query, Response

from meinimpact.api import schemas
from meinimpact.api.dependencies import get_place_request_repository
from meinimpact.infrastructure.demand.postgres_place_request_repository import (
    PostgresPlaceRequestRepository,
)
from meinimpact.services.new_places import missing_places

router = APIRouter(prefix="/v1/places", tags=["places"])


@router.get("/requested")
async def requested_places(
    response: Response,
    limit: int = Query(default=10, ge=1, le=50),
    place_requests: PostgresPlaceRequestRepository = Depends(
        get_place_request_repository
    ),
) -> list[schemas.RequestedPlace]:
    """Kreise people asked for that no place file covers yet, most asked
    for first."""
    response.headers["Cache-Control"] = "no-store"
    missing = missing_places(await place_requests.most_requested(), limit)
    return [schemas.RequestedPlace(kreis=m.kreis, name=m.name) for m in missing]

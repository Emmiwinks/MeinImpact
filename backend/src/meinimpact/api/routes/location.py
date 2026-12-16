"""Where a PLZ lies: the one request that carries a user's PLZ.

The app asks once, when the PLZ is entered, and keeps the answer on the
device; afterwards it only ever sends the Kreis. The PLZ travels in the
body, so the access log never shows it, and nothing here stores it. A Kreis
without local coverage is counted for the new-place queue, without the PLZ
or anything about the caller (services/new_places.py).
"""

import logging

from fastapi import APIRouter, Depends, HTTPException, Request, status

from meinimpact.api import schemas
from meinimpact.api.dependencies import (
    get_place_request_repository,
    get_plz_index,
    require_principal,
)
from meinimpact.infrastructure.demand.postgres_place_request_repository import (
    PostgresPlaceRequestRepository,
)
from meinimpact.infrastructure.geo.locality import Coverage, coverage_of
from meinimpact.infrastructure.geo.plz import PlzIndex
from meinimpact.infrastructure.mdb.wks_service import MdbInfo, WksService
from meinimpact.services.new_places import today

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/v1/location",
    tags=["location"],
    dependencies=[Depends(require_principal)],
)


def get_wks(request: Request) -> WksService:
    wks: WksService = request.app.state.wks_service
    return wks


def mdb_options(results: list[MdbInfo]) -> list[schemas.MdbOption]:
    return [
        schemas.MdbOption(
            wahlkreis_nr=r.wahlkreis_nr,
            wahlkreis_name=r.wahlkreis_name,
            mdb_name=r.mdb_name,
            mdb_party=r.mdb_party,
            mdb_link=r.mdb_link,
        )
        for r in results
    ]


@router.post("")
async def locate_plz(
    request: schemas.LocationRequest,
    plz_index: PlzIndex = Depends(get_plz_index),
    wks: WksService = Depends(get_wks),
    place_requests: PostgresPlaceRequestRepository = Depends(
        get_place_request_repository
    ),
) -> schemas.LocationResponse:
    """Returns the PLZ's Kreis, point, members of the Bundestag and what
    the app has topics from there.

    404 when the PLZ is unknown. Without the Bundestag data the location
    still comes back, with no Wahlkreise.
    """
    location = plz_index.locate(request.plz)
    if location is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Unknown PLZ."
        )
    wahlkreise = await wks.lookup_with_fallback(request.plz) if wks.is_healthy else []
    coverage = coverage_of(location.kreis)
    if coverage is not Coverage.LOCAL:
        try:
            await place_requests.record(location.kreis, today())
            await place_requests.commit()
        except Exception:  # the lookup matters more than the count
            logger.exception("Could not count the request for %s", location.kreis)
    return schemas.LocationResponse(
        kreis=location.kreis,
        lat=location.point.lat,
        lon=location.point.lon,
        wahlkreise=mdb_options(wahlkreise),
        coverage=coverage.value,
    )

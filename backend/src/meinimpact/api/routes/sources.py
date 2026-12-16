"""GET /v1/sources: which registries the app reads, for meinimpact.de.

Public and static per deploy: it reads only the place files, never the
database or anything about users.
"""

from fastapi import APIRouter, Response

from meinimpact import places as covered
from meinimpact.api import schemas
from meinimpact.infrastructure.listings.catalog import public_sources

router = APIRouter(prefix="/v1/sources", tags=["sources"])


@router.get("")
async def get_sources(response: Response) -> schemas.SourcesResponse:
    response.headers["Cache-Control"] = "public, max-age=3600"
    return schemas.SourcesResponse(
        places=[
            schemas.SourcePlaceResponse(
                key=place.key,
                name=place.name,
                level=place.level.value,
                parent=place.parent,
            )
            for place in covered.LIVE
        ],
        sources=[
            schemas.PublicSourceResponse(
                place=source.place, name=source.name, kind=source.kind, url=source.url
            )
            for source in public_sources()
        ],
    )

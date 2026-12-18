"""Composition root for opportunity ingestion.

The only place that knows which concrete parts make up a production run:
the configured registries and detail readers, Mistral enrichment and the
Postgres store. Everything it wires is replaceable on its own.
"""

import logging
from datetime import UTC, datetime, timedelta

from meinimpact.core.config import Settings
from meinimpact.infrastructure.ai.bundler import Bundler
from meinimpact.infrastructure.ai.listing_enricher import ListingEnricher
from meinimpact.infrastructure.ai.mistral_json import MistralJsonCompleter
from meinimpact.infrastructure.ai.usage import Price
from meinimpact.infrastructure.council.offices import (
    FRAKTION_OFFICES,
    check_sources,
    load_offices,
)
from meinimpact.infrastructure.council.oparl_members import fetch_council_members
from meinimpact.infrastructure.council.postgres_council_repository import (
    PostgresCouncilRepository,
)
from meinimpact.infrastructure.database import Database
from meinimpact.infrastructure.listings.catalog import (
    OPARL_BODIES,
    default_detail_readers,
    default_district_matchers,
    default_sources,
)
from meinimpact.infrastructure.listings.http import PoliteHttpClient
from meinimpact.infrastructure.listings.sources.oparl import OParlBody
from meinimpact.infrastructure.opportunities.postgres_opportunity_repository import (
    PostgresOpportunityRepository,
)
from meinimpact.infrastructure.pipeline.ingestion import (
    IngestionSummary,
    RunBudget,
    run_ingestion,
)
from meinimpact.services.recipients import is_local_body

logger = logging.getLogger(__name__)

MEMBER_SYNC_INTERVAL = timedelta(days=7)


class IngestionNotConfiguredError(RuntimeError):
    """Raised when a required provider key is missing."""


async def run_configured_ingestion(settings: Settings) -> IngestionSummary:
    if not settings.mistral_api_key:
        raise IngestionNotConfiguredError(
            "Ingestion requires MEINIMPACT_MISTRAL_API_KEY"
        )
    completer = MistralJsonCompleter(
        api_key=settings.mistral_api_key,
        base_url=settings.mistral_base_url,
        model=settings.mistral_extraction_model,
    )
    # The bundler's list pass answers with groups over the whole pool
    bundle_completer = MistralJsonCompleter(
        api_key=settings.mistral_api_key,
        base_url=settings.mistral_base_url,
        model=settings.mistral_extraction_model,
        max_tokens=2000,
    )
    database = Database(settings.database_url)
    try:
        async with (
            PoliteHttpClient() as http,
            database.session_factory() as session,
        ):
            summary = await run_ingestion(
                sources=default_sources(http),
                detail_readers=default_detail_readers(http),
                enricher=ListingEnricher(completer, default_district_matchers()),
                store=PostgresOpportunityRepository(session),
                bundler=Bundler(bundle_completer),
                budget=RunBudget(
                    price=Price(
                        settings.mistral_extraction_eur_per_m_input,
                        settings.mistral_extraction_eur_per_m_output,
                    ),
                    max_eur=settings.ingestion_max_cost_eur,
                    version_bump_max_eur=settings.ingestion_version_bump_max_cost_eur,
                ),
            )
            for body in OPARL_BODIES:
                try:
                    await sync_council_members(
                        http,
                        PostgresCouncilRepository(session),
                        summary,
                        now=datetime.now(UTC),
                        body=body,
                    )
                except Exception as exc:  # letters fall back to stale members
                    logger.exception("Council member sync failed: %s", body.source_id)
                    summary.errors.append(
                        f"Ratsmitglieder {body.locality}: {type(exc).__name__}: {exc}"
                    )
            return summary
    finally:
        await completer.aclose()
        await bundle_completer.aclose()
        await database.close()


async def sync_council_members(
    http: PoliteHttpClient,
    repository: PostgresCouncilRepository,
    summary: IngestionSummary,
    *,
    now: datetime,
    body: OParlBody,
) -> None:
    """Refreshes the members letters go to, at most once a week (a full
    OParl walk takes about ten minutes), and checks the office addresses
    against their source pages. Fraktionen without a known office address
    are reported, unless their members only sit on district and village
    councils, where letters list names only (seen live: Fraktionen
    dissolved in 2024 that OParl still shows there)."""
    last = await repository.last_synced(body.source_id)
    if last is not None and now - last < MEMBER_SYNC_INTERVAL:
        summary.council_members_synced_at = last.isoformat()
        return
    members = await fetch_council_members(http, body, today=now.date())
    await repository.replace(body.source_id, members, synced_at=now)
    summary.council_members = len(members)
    summary.council_members_synced_at = now.isoformat()
    unknown = sorted(
        {
            m.fraktion_name or m.fraktion_url
            for m in members
            if m.fraktion_url
            and m.fraktion_url not in FRAKTION_OFFICES
            and not is_local_body(m.organization_name)
        }
    )
    summary.contacts.extend(
        f"{body.locality}: Fraktion ohne Büro-Adresse: {name}" for name in unknown
    )
    summary.contacts.extend(
        f"{body.locality}: {problem}"
        for problem in await check_sources(http, load_offices(body.region))
    )

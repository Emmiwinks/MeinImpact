#!/usr/bin/env python3
"""Draft letters with real Mistral for a fixed sample of inputs and stances.

Checks issues #23 and #24 by eye: strong, mild and empty notes, each with
all five stance chips (15 letters, 15 Mistral calls). Uses one fixed,
made-up council decision, so no database is needed. Prints each letter
with its input; nothing is stored.

  docker compose exec api python scripts/sample_letter_stances.py
  # or only some stances:
  docker compose exec api python scripts/sample_letter_stances.py for open
"""

import asyncio
import sys
import uuid
from datetime import UTC, date, datetime

from meinimpact.core.config import get_settings
from meinimpact.domain.entities import Opportunity
from meinimpact.domain.letters import LetterStance
from meinimpact.infrastructure.ai.mistral_client import MistralTextGenerator
from meinimpact.services.draft_service import DraftService

DECISION = Opportunity(
    id=uuid.UUID(int=1),
    source_org="Ratsinformationssystem Dresden",
    source_url="https://ratsinfo.dresden.de/",
    kind="decision",
    status="open",
    region="dresden",
    locality="Landeshauptstadt Dresden",
    organizer="Ausschuss für Stadtentwicklung",
    title="Soll an der Bautzner Straße ein geschützter Radweg gebaut werden?",
    summary=(
        "Die Stadt will auf 1,2 km einen baulich getrennten Radweg anlegen. "
        "Dafür fallen 80 Parkplätze weg."
    ),
    affected_tags=("Verkehr",),
    lebenslagen=(),
    werte_relevanz={},
    pro_argumente=("Sicherer für Radfahrende", "Weniger Unfälle an Kreuzungen"),
    contra_argumente=("80 Parkplätze fallen weg", "Lieferverkehr wird schwieriger"),
    personal_impact_snippets={},
    everyday_relevance=4,
    accessibility=4,
    districts=("Radeberger Vorstadt",),
    opens_on=None,
    closes_on=date(2027, 1, 20),
    support_count=None,
    support_goal=None,
    support_count_as_of=None,
    first_seen_at=datetime(2026, 12, 1, tzinfo=UTC),
)

INPUTS = {
    "strong": (
        "Das ist eine absolute Frechheit! Seit Jahren passiert hier nichts, "
        "und jetzt wird wieder nur geredet. Ich will diesen Radweg sofort."
    ),
    "mild": "Ich fände den Radweg eigentlich ganz gut.",
    "empty": "",
}


async def main(stances: list[LetterStance]) -> None:
    """Drafts and prints one letter per input and stance."""
    settings = get_settings()
    if not settings.mistral_api_key:
        raise SystemExit("MEINIMPACT_MISTRAL_API_KEY is not set")
    service = DraftService(
        MistralTextGenerator(
            api_key=settings.mistral_api_key,
            base_url=settings.mistral_base_url,
            model=settings.mistral_letter_model,
        )
    )
    for label, notes in INPUTS.items():
        for stance in stances:
            chunks = [c async for c in service.stream_letter(DECISION, notes, stance)]
            letter = "".join(chunks).strip()
            print(f"===== input={label} stance={stance.value} =====")
            print(f"notes: {notes or '(leer)'}\n")
            print(letter)
            print(f"\n({len(letter.split())} Wörter)\n")


if __name__ == "__main__":
    picked = [LetterStance(s) for s in sys.argv[1:]] or list(LetterStance)
    asyncio.run(main(picked))

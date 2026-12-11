"""What came of a council decision, read from OParl (Mein Impact, #31).

A paper lists its consultations: each is one body discussing it at one
meeting, deciding ("beschließend") or only advising. The consultation's
agenda item carries the `result` once the meeting is over (Dresden, seen
live 2026-12-09: "Zustimmung", "Zustimmung mit Änderung", "Ablehnung",
"Vertagung", "Ersetzung", "1. Lesung abgeschlossen" ...), set from during
the meeting to about a week after it. A postponed item reuses its
consultation at the next meeting, with a new agenda item there.

Meetings never set `cancelled` in Dresden; a cancelled one says so in its
name ("... - abgesagt"). Its steps are left out.

The signed decision ("Beschlussausfertigung") is a file of the paper.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

import httpx

from meinimpact.infrastructure.listings.http import PoliteHttpClient
from meinimpact.infrastructure.listings.parsing import clean_text
from meinimpact.infrastructure.listings.sources.oparl import (
    DECIDING_ROLE,
    OParlBody,
    https,
)

_DECISION_FILE = "beschlussausfertigung"
_CANCELLED = "abgesagt"


@dataclass(frozen=True, slots=True)
class CouncilStep:
    """One body's meeting on the paper."""

    agenda_item_url: str
    meeting_on: date
    body: str
    deciding: bool
    # The agenda item's result as OParl says it; None until there is one
    result: str | None


def is_final(result: str | None) -> bool:
    """Whether a result settles the paper at that step: not missing, not
    postponed, not only a first reading."""
    if not result:
        return False
    lowered = result.lower()
    return not lowered.startswith("vertagung") and "lesung" not in lowered


@dataclass(frozen=True, slots=True)
class CouncilOutcome:
    # Oldest meeting first
    steps: tuple[CouncilStep, ...]
    decision_url: str | None

    @property
    def decided(self) -> CouncilStep | None:
        """The latest deciding step with a final result."""
        final = [s for s in self.steps if s.deciding and is_final(s.result)]
        return final[-1] if final else None


def decision_file_url(paper: Mapping[str, Any]) -> str | None:
    """The newest signed decision among the paper's files."""
    files = [
        f
        for f in paper.get("auxiliaryFile") or []
        if isinstance(f, dict)
        and _DECISION_FILE in str(f.get("name") or "").lower()
        and f.get("accessUrl")
    ]
    if not files:
        return None
    newest = max(files, key=lambda f: str(f.get("date") or f.get("created") or ""))
    return https(str(newest["accessUrl"]))


class OParlOutcomeReader:
    """Reads the steps of papers of one OParl body.

    `known` steps with a final result are taken as they are, so a settled
    step costs no more requests. Meetings and body names are cached for
    the reader's lifetime (one round).
    """

    def __init__(self, http: PoliteHttpClient, body: OParlBody) -> None:
        self._http = http
        self._body = body
        self._meetings: dict[str, Mapping[str, Any]] = {}
        self._names: dict[str, str] = {}

    async def read(
        self,
        external_id: str,
        *,
        today: date,
        known: Mapping[str, CouncilStep] | None = None,
    ) -> CouncilOutcome | None:
        """None when the paper is gone or not public (404)."""
        known = known or {}
        paper = await self._get(f"{self._body.body_url}/papers/{external_id}")
        if paper is None:
            return None
        steps: list[CouncilStep] = []
        for consultation in paper.get("consultation") or []:
            if not isinstance(consultation, dict):
                continue
            step = await self._step(consultation, today=today, known=known)
            if step is not None:
                steps.append(step)
        steps.sort(key=lambda s: s.meeting_on)
        return CouncilOutcome(steps=tuple(steps), decision_url=decision_file_url(paper))

    async def _step(
        self,
        consultation: Mapping[str, Any],
        *,
        today: date,
        known: Mapping[str, CouncilStep],
    ) -> CouncilStep | None:
        agenda_item = consultation.get("agendaItem")
        meeting_url = consultation.get("meeting")
        if not agenda_item or not meeting_url:
            return None
        agenda_item_url = https(str(agenda_item))
        settled = known.get(agenda_item_url)
        if settled is not None and is_final(settled.result):
            return settled

        meeting = await self._meeting(https(str(meeting_url)))
        start = meeting.get("start") if meeting else None
        if not meeting or not start:
            return None
        if meeting.get("cancelled") or _CANCELLED in str(meeting.get("name")).lower():
            return None
        meeting_on = datetime.fromisoformat(str(start)).date()
        organizations = consultation.get("organization") or meeting.get("organization")
        body = (
            await self._body_name(https(str(organizations[0]))) if organizations else ""
        )

        result: str | None = None
        if meeting_on <= today:
            item = await self._get(agenda_item_url)
            raw = (item or {}).get("result")
            result = clean_text(str(raw)) if raw else None
        return CouncilStep(
            agenda_item_url=agenda_item_url,
            meeting_on=meeting_on,
            body=body,
            deciding=consultation.get("role") == DECIDING_ROLE,
            result=result,
        )

    async def _meeting(self, url: str) -> Mapping[str, Any] | None:
        if url not in self._meetings:
            payload = await self._get(url)
            if payload is None:
                return None
            self._meetings[url] = payload
        return self._meetings[url]

    async def _body_name(self, url: str) -> str:
        if url not in self._names:
            payload = await self._get(url)
            self._names[url] = clean_text(str((payload or {}).get("name") or ""))
        return self._names[url]

    async def _get(self, url: str) -> Mapping[str, Any] | None:
        try:
            response = await self._http.get(url)
        except httpx.HTTPStatusError as error:
            if error.response.status_code == 404:
                return None
            raise
        return response.json()  # type: ignore[no-any-return]

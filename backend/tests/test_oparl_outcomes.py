"""Reading what came of a council decision from OParl, against a fake server.

Payloads are trimmed from the live Dresden endpoint (2026-12-09): the
Windräder petition P0140/26 (postponed three times, next on 17.12.), the
Luftbad motion A0193/26 (replaced, signed decision filed) and the Kita
paper V0908/26 (advised by a committee, decided with changes).
"""

from datetime import date
from typing import Any

import httpx

from meinimpact.infrastructure.council.oparl_outcomes import (
    CouncilOutcome,
    CouncilStep,
    OParlOutcomeReader,
    decision_file_url,
    is_final,
)
from meinimpact.infrastructure.listings.http import CrawlPolicy, PoliteHttpClient
from meinimpact.places.defs.dresden import COUNCIL as DRESDEN

TODAY = date(2026, 12, 9)
_BODY = "http://oparl.dresden.de/bodies/0001"


def _consultation(
    agenda_item: int, meeting: int, role: str, organization: str = "gr/1"
) -> dict[str, Any]:
    return {
        "agendaItem": f"{_BODY}/agendaitems/{agenda_item}",
        "meeting": f"{_BODY}/meetings/{meeting}",
        "organization": [f"{_BODY}/organizations/{organization}"],
        "role": role,
    }


def _meeting(name: str, start: str) -> dict[str, Any]:
    return {"name": name, "start": start}


def _result(result: str | None) -> dict[str, Any]:
    return {"result": result} if result else {}


_OBJECTS: dict[str, dict[str, Any]] = {
    # Windräder: one consultation, put on four Stadtrat agendas
    "/bodies/0001/papers/vo/30796": {
        "reference": "P0140/26",
        "paperType": "Petition",
        "consultation": [
            _consultation(244005, 15826, "beschließend"),
            _consultation(245609, 15828, "beschließend"),
            _consultation(247333, 15829, "beschließend"),
            _consultation(249035, 15831, "beschließend"),
        ],
        "auxiliaryFile": [{"name": "Petition_P0140_26_öffentlich"}],
    },
    "/bodies/0001/meetings/15826": _meeting(
        "25. Sitzung des Stadtrates", "2026-09-24T16:00:00+02:00"
    ),
    "/bodies/0001/meetings/15828": _meeting(
        "26. Sitzung des Stadtrates", "2026-10-29T16:00:00+01:00"
    ),
    "/bodies/0001/meetings/15829": _meeting(
        "27. Sitzung des Stadtrates", "2026-11-26T16:00:00+01:00"
    ),
    "/bodies/0001/meetings/15831": _meeting(
        "28. Sitzung des Stadtrates", "2026-12-17T16:00:00+01:00"
    ),
    "/bodies/0001/agendaitems/244005": _result("Vertagung"),
    "/bodies/0001/agendaitems/245609": _result("Vertagung"),
    "/bodies/0001/agendaitems/247333": _result("Vertagung"),
    "/bodies/0001/agendaitems/249035": _result(None),
    "/bodies/0001/organizations/gr/1": {"name": "Stadtrat"},
    "/bodies/0001/organizations/gr/10": {"name": "Jugendhilfeausschuss"},
    # Luftbad: postponed by the mover, then replaced; the signed decision
    "/bodies/0001/papers/vo/30587": {
        "reference": "A0193/26",
        "consultation": [
            _consultation(242694, 15825, "beschließend"),
            _consultation(247276, 15829, "beschließend"),
            # On the agenda of a cancelled day, never held
            _consultation(1, 15820, "beschließend"),
        ],
        "auxiliaryFile": [
            {
                "name": "Ersetzungsantrag_SR_A0193_26_Grüne",
                "accessUrl": f"{_BODY}/downloadfiles/a/00911111.pdf",
                "date": "2026-11-20",
            },
            {
                "name": "Beschlussausfertigung_SR_A0193_26_mU",
                "accessUrl": f"{_BODY}/downloadfiles/a/00924249.pdf",
                "date": "2026-12-03",
            },
        ],
    },
    "/bodies/0001/meetings/15825": _meeting(
        "24. Sitzung des Stadtrates", "2026-09-03T16:00:00+02:00"
    ),
    "/bodies/0001/meetings/15820": _meeting(
        "20.2 Sitzung des Stadtrates - Abrechnung Fortsetzungstag - abgesagt",
        "2026-03-27T15:00:00+01:00",
    ),
    "/bodies/0001/agendaitems/242694": _result("Vertagung durch Einreicher"),
    "/bodies/0001/agendaitems/247276": _result("Ersetzung"),
    # Kita: committee first reading, council decides
    "/bodies/0001/papers/vo/30602": {
        "consultation": [
            _consultation(241724, 15800, "1. Lesung         (federführend)", "gr/10"),
            _consultation(247265, 15829, "beschließend"),
        ],
    },
    "/bodies/0001/meetings/15800": _meeting(
        "Jugendhilfeausschuss", "2026-08-20T16:30:00+02:00"
    ),
    "/bodies/0001/agendaitems/241724": _result("1. Lesung abgeschlossen"),
    "/bodies/0001/agendaitems/247265": _result("Zustimmung mit Änderung"),
}


async def _no_sleep(_: float) -> None:
    return None


def _server() -> tuple[PoliteHttpClient, list[str]]:
    requested: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/robots.txt":
            return httpx.Response(404)
        requested.append(path)
        assert request.url.scheme == "https"
        found = _OBJECTS.get(path)
        return httpx.Response(200, json=found) if found else httpx.Response(404)

    http = PoliteHttpClient(
        policy=CrawlPolicy(default_delay_s=0),
        client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
        sleep=_no_sleep,
    )
    return http, requested


async def test_postponed_petition_runs_on_to_its_next_meeting() -> None:
    http, requested = _server()
    outcome = await OParlOutcomeReader(http, DRESDEN).read("vo/30796", today=TODAY)

    assert outcome is not None
    assert [(s.meeting_on, s.body, s.deciding, s.result) for s in outcome.steps] == [
        (date(2026, 9, 24), "Stadtrat", True, "Vertagung"),
        (date(2026, 10, 29), "Stadtrat", True, "Vertagung"),
        (date(2026, 11, 26), "Stadtrat", True, "Vertagung"),
        (date(2026, 12, 17), "Stadtrat", True, None),
    ]
    assert outcome.decided is None
    assert outcome.decision_url is None
    # The upcoming meeting's agenda item is not asked: no result yet
    assert "/bodies/0001/agendaitems/249035" not in requested
    # Body names are read once
    assert requested.count("/bodies/0001/organizations/gr/1") == 1


async def test_replaced_motion_is_decided_with_its_signed_decision() -> None:
    http, _ = _server()
    outcome = await OParlOutcomeReader(http, DRESDEN).read("vo/30587", today=TODAY)

    assert outcome is not None
    # The cancelled day is left out
    assert [s.result for s in outcome.steps] == [
        "Vertagung durch Einreicher",
        "Ersetzung",
    ]
    assert outcome.decided == outcome.steps[-1]
    assert outcome.decision_url == (
        "https://oparl.dresden.de/bodies/0001/downloadfiles/a/00924249.pdf"
    )


async def test_first_reading_is_an_advisory_step() -> None:
    http, _ = _server()
    outcome = await OParlOutcomeReader(http, DRESDEN).read("vo/30602", today=TODAY)

    assert outcome is not None
    committee, council = outcome.steps
    assert (committee.body, committee.deciding) == ("Jugendhilfeausschuss", False)
    assert outcome.decided == council
    assert council.result == "Zustimmung mit Änderung"


async def test_settled_steps_cost_no_request() -> None:
    http, requested = _server()
    known = CouncilStep(
        agenda_item_url="https://oparl.dresden.de/bodies/0001/agendaitems/247265",
        meeting_on=date(2026, 11, 26),
        body="Stadtrat",
        deciding=True,
        result="Zustimmung mit Änderung",
    )

    outcome = await OParlOutcomeReader(http, DRESDEN).read(
        "vo/30602", today=TODAY, known={known.agenda_item_url: known}
    )

    assert outcome is not None
    assert outcome.decided == known
    assert "/bodies/0001/agendaitems/247265" not in requested
    assert "/bodies/0001/meetings/15829" not in requested


async def test_gone_paper_reads_as_none() -> None:
    http, _ = _server()
    assert await OParlOutcomeReader(http, DRESDEN).read("vo/1", today=TODAY) is None


def test_final_results_settle_a_step() -> None:
    assert is_final("Zustimmung")
    assert is_final("Ablehnung")
    assert is_final("Ersetzung")
    assert not is_final(None)
    assert not is_final("Vertagung durch Einreicher")
    assert not is_final("1. Lesung abgeschlossen")


def test_decided_takes_the_latest_final_deciding_step() -> None:
    def step(day: int, deciding: bool, result: str | None) -> CouncilStep:
        return CouncilStep(
            agenda_item_url=f"a{day}",
            meeting_on=date(2026, 11, day),
            body="Stadtrat",
            deciding=deciding,
            result=result,
        )

    advisory = step(1, False, "Zustimmung")
    assert CouncilOutcome(steps=(advisory,), decision_url=None).decided is None
    final = step(2, True, "Ablehnung")
    assert (
        CouncilOutcome(
            steps=(advisory, final, step(3, True, None)), decision_url=None
        ).decided
        == final
    )


def test_decision_file_needs_a_link() -> None:
    assert (
        decision_file_url({"auxiliaryFile": [{"name": "Beschlussausfertigung"}]})
        is None
    )

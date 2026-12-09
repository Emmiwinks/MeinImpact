"""Draft service tests."""

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, date, datetime

import pytest

from meinimpact.domain.entities import Opportunity
from meinimpact.domain.letters import LetterStance
from meinimpact.infrastructure.ai.dummy_generator import DummyTextGenerator
from meinimpact.services.draft_service import DraftService, build_prompt

DECISION = Opportunity(
    id=uuid.UUID(int=7),
    source_org="Ratsinformationssystem Dresden",
    source_url="https://ratsinfo.dresden.de/vo0050.asp?__kvonr=1",
    kind="decision",
    status="open",
    region="dresden",
    locality="Landeshauptstadt Dresden",
    organizer="Ausschuss für Stadtentwicklung",
    title="Soll der Radweg an der Bautzner Straße gebaut werden?",
    summary="Die Stadt will einen geschützten Radweg bauen.",
    affected_tags=("Verkehr",),
    lebenslagen=(),
    werte_relevanz={},
    pro_argumente=("Sicherer für Radfahrende",),
    contra_argumente=("Weniger Parkplätze",),
    personal_impact_snippets={},
    everyday_relevance=4,
    accessibility=4,
    districts=("Radeberger Vorstadt",),
    opens_on=None,
    closes_on=date(2026, 11, 26),
    support_count=None,
    support_goal=None,
    support_count_as_of=None,
    first_seen_at=datetime(2026, 11, 8, tzinfo=UTC),
)


def test_prompt_carries_the_decision_and_the_users_notes() -> None:
    prompt = build_prompt(DECISION, "  Ich fahre dort täglich zur Arbeit.  ")

    assert "„Ausschuss für Stadtentwicklung“" in prompt
    assert "am 26.11.2026" in prompt
    assert "Soll der Radweg an der Bautzner Straße gebaut werden?" in prompt
    assert "Sicherer für Radfahrende" in prompt
    assert "Weniger Parkplätze" in prompt
    assert "<<<\nIch fahre dort täglich zur Arbeit.\n>>>" in prompt


def test_prompt_without_notes_asks_for_a_neutral_letter() -> None:
    for notes in (None, "   "):
        prompt = build_prompt(DECISION, notes)
        assert "<<<" not in prompt
        assert "Bleib neutral" in prompt


STRONG_NOTES = "Diese Planung ist ein Skandal. Stoppen Sie das sofort!"
MILD_NOTES = "Ich fände den Radweg eigentlich ganz gut."
SITUATION_NOTES = "Ich fahre dort täglich mit dem Rad zur Arbeit."

POSITIONED = {
    LetterStance.STRONGLY_AGAINST: ("entschieden gegen die Vorlage", "gegen"),
    LetterStance.AGAINST: ("gegen die Vorlage", "gegen"),
    LetterStance.FOR: ("für die Vorlage", "für"),
    LetterStance.STRONGLY_FOR: ("entschieden für die Vorlage", "für"),
}
STRONG = {LetterStance.STRONGLY_AGAINST, LetterStance.STRONGLY_FOR}


def test_open_stance_is_the_default() -> None:
    assert build_prompt(DECISION, None) == build_prompt(
        DECISION, None, LetterStance.OPEN
    )
    assert build_prompt(DECISION, MILD_NOTES) == build_prompt(
        DECISION, MILD_NOTES, LetterStance.OPEN
    )


def test_open_stance_without_notes_keeps_the_balanced_letter() -> None:
    prompt = build_prompt(DECISION, "", LetterStance.OPEN)

    assert "Bleib neutral" in prompt
    assert "kurze Rückmeldung, wie das Gremium abstimmen will" in prompt
    assert "Die Person ist" not in prompt
    assert "bittet ausdrücklich darum" not in prompt


@pytest.mark.parametrize("stance", list(POSITIONED))
def test_a_chip_without_notes_takes_a_clear_side(stance: LetterStance) -> None:
    position, vote = POSITIONED[stance]

    prompt = build_prompt(DECISION, None, stance)

    assert f"Die Person ist {position}." in prompt
    assert f"bittet ausdrücklich darum, {vote} die Vorlage zu stimmen" in prompt
    assert "Bleib neutral" not in prompt
    assert "kurze Rückmeldung" not in prompt
    assert "<<<" not in prompt


@pytest.mark.parametrize("stance", list(POSITIONED))
def test_strong_chips_ask_for_emphasis_and_plain_ones_for_firmness(
    stance: LetterStance,
) -> None:
    prompt = build_prompt(DECISION, None, stance)

    assert ("Schreib mit Nachdruck" in prompt) == (stance in STRONG)
    assert ("Schreib bestimmt und eindeutig" in prompt) == (stance not in STRONG)
    assert "relativier" in prompt.lower()


@pytest.mark.parametrize("notes", [STRONG_NOTES, MILD_NOTES])
def test_notes_carry_position_and_intensity_through(notes: str) -> None:
    prompt = build_prompt(DECISION, notes, LetterStance.OPEN)

    assert f"<<<\n{notes}\n>>>" in prompt
    assert "Übernimm ihre Position und ihre Tonlage" in prompt
    assert "ist der Brief genauso deutlich und zugespitzt" in prompt
    assert "bleibt er zurückhaltend" in prompt
    assert "Schwäche nichts ab" in prompt
    assert "Bleib neutral" not in prompt


def test_notes_without_a_direction_and_an_open_chip_take_no_side() -> None:
    prompt = build_prompt(DECISION, SITUATION_NOTES, LetterStance.OPEN)

    assert "ihre Position ergibt sich allein aus ihren Worten" in prompt
    assert "ergreif selbst keine Partei" in prompt
    assert "Gewählte Haltung" not in prompt
    assert "Ist die Person für oder gegen die Vorlage" in prompt


@pytest.mark.parametrize("stance", list(POSITIONED))
@pytest.mark.parametrize("notes", [STRONG_NOTES, MILD_NOTES, SITUATION_NOTES])
def test_own_words_win_over_the_chip(notes: str, stance: LetterStance) -> None:
    position, vote = POSITIONED[stance]

    prompt = build_prompt(DECISION, notes, stance)

    assert f"<<<\n{notes}\n>>>" in prompt
    assert "Bestimme die Richtung des Briefs zuerst allein aus ihren" in prompt
    assert f"die Haltung „{position}“ angetippt" in prompt
    assert "Ihre eigenen Worte haben Vorrang" in prompt
    assert "gilt für alles, was ihre Worte offenlassen" in prompt
    # The chip comes after the user's words, and the request names no
    # direction of its own, so the chip cannot outvote the words.
    assert prompt.index("<<<") < prompt.index("angetippt")
    assert f"{vote} die Vorlage zu stimmen" not in prompt
    assert "Ist die Person für oder gegen die Vorlage" in prompt
    assert ("Schreib mit Nachdruck" in prompt) == (stance in STRONG)


@pytest.mark.parametrize("stance", list(LetterStance))
@pytest.mark.parametrize("notes", [None, STRONG_NOTES, MILD_NOTES])
def test_every_prompt_keeps_the_civility_floor(
    notes: str | None, stance: LetterStance
) -> None:
    prompt = build_prompt(DECISION, notes, stance)

    assert "keine Beleidigungen" in prompt
    assert "Drohungen" in prompt
    assert "unbelegten Vorwürfe" in prompt
    assert "harte, sachliche Kritik" in prompt
    assert "nie gegen Menschen" in prompt
    assert "Unterstellungen von Unfähigkeit oder böser" in prompt


@pytest.mark.parametrize("stance", list(LetterStance))
@pytest.mark.parametrize("notes", [None, STRONG_NOTES, SITUATION_NOTES])
def test_every_prompt_forbids_invented_facts_and_placeholders(
    notes: str | None, stance: LetterStance
) -> None:
    prompt = build_prompt(DECISION, notes, stance)

    assert "Über die Person weißt du nur, was in ihrem Anliegen" in prompt
    assert "neue Tatsachen nicht" in prompt
    assert "kein Platzhalter wie „[Ihr Name]“" in prompt


def test_a_mere_situation_is_not_a_stance() -> None:
    prompt = build_prompt(DECISION, SITUATION_NOTES, LetterStance.OPEN)

    assert "hat damit noch keine Seite gewählt" in prompt
    assert "schließ nicht" in prompt


async def test_draft_service_passes_the_stance_into_the_prompt() -> None:
    prompts: list[str] = []

    class Recording(DummyTextGenerator):
        async def stream_text(self, prompt: str) -> AsyncIterator[str]:
            prompts.append(prompt)
            yield "ok"

    service = DraftService(Recording())
    _ = [c async for c in service.stream_letter(DECISION, None, LetterStance.FOR)]

    assert "Die Person ist für die Vorlage." in prompts[0]


async def test_draft_service_streams_tokens() -> None:
    service = DraftService(DummyTextGenerator())

    chunks = [chunk async for chunk in service.stream_letter(DECISION, None)]

    assert "".join(chunks).strip()

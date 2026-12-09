"""Where a tracked action stands, for Mein Impact (#31).

Running or ended, the signature count of a petition, and for a council
decision the meetings on it. Served with the news feed, for every tracked
action, so the app matches it on the device like the news.

A council decision ends when its deciding body reached a final result
(`oparl_outcomes.is_final`); a postponed one runs on to its next meeting,
also while its registry listing is gone between meetings. Every other
action ends at its deadline, when its registry marks it closed, or when it
dropped off the registry listing (then on the day it was last seen).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from meinimpact.infrastructure.council.oparl_outcomes import (
    CouncilOutcome,
    CouncilStep,
)
from meinimpact.infrastructure.listings.model import ActionKind, ListingStatus


@dataclass(frozen=True, slots=True)
class CouncilStatus:
    # What the app shows, oldest first: only the decisive step once there is
    # one, otherwise every step so far and the ones planned
    steps: tuple[CouncilStep, ...]
    decision_url: str | None


@dataclass(frozen=True, slots=True)
class ImpactStatus:
    ended: bool
    # The deadline, or for a decision its next (or deciding) meeting
    closes_on: date | None
    # Known end day once ended; None while running or when unknown
    ended_on: date | None
    support_count: int | None
    support_goal: int | None
    council: CouncilStatus | None


@dataclass(frozen=True, slots=True)
class StatusFacts:
    """The registry facts of one tracked action that its status needs."""

    kind: str
    active: bool
    status: str
    closes_on: date | None
    last_seen_on: date
    support_count: int | None
    support_goal: int | None


def status_of(
    facts: StatusFacts,
    *,
    steps: Sequence[CouncilStep] = (),
    decision_url: str | None = None,
    today: date,
) -> ImpactStatus:
    if facts.kind == ActionKind.DECISION.value:
        return _decision_status(facts, steps, decision_url, today)
    deadline_passed = facts.closes_on is not None and facts.closes_on < today
    ended = (
        not facts.active
        or facts.status == ListingStatus.CLOSED.value
        or deadline_passed
    )
    ended_on: date | None = None
    if deadline_passed:
        ended_on = facts.closes_on
    elif not facts.active:
        ended_on = facts.last_seen_on
    return ImpactStatus(
        ended=ended,
        closes_on=facts.closes_on,
        ended_on=ended_on,
        support_count=facts.support_count,
        support_goal=facts.support_goal,
        council=None,
    )


def _decision_status(
    facts: StatusFacts,
    steps: Sequence[CouncilStep],
    decision_url: str | None,
    today: date,
) -> ImpactStatus:
    outcome = CouncilOutcome(steps=tuple(steps), decision_url=decision_url)
    decided = outcome.decided
    council = (
        CouncilStatus(
            steps=(decided,) if decided else outcome.steps, decision_url=decision_url
        )
        if steps or decision_url
        else None
    )
    if decided is not None:
        return ImpactStatus(
            ended=True,
            closes_on=decided.meeting_on,
            ended_on=decided.meeting_on,
            support_count=None,
            support_goal=None,
            council=council,
        )
    upcoming = [s for s in steps if s.meeting_on >= today]
    next_meeting = min(
        (s.meeting_on for s in upcoming if s.deciding),
        default=min((s.meeting_on for s in upcoming), default=None),
    )
    return ImpactStatus(
        ended=False,
        closes_on=next_meeting or facts.closes_on,
        ended_on=None,
        support_count=None,
        support_goal=None,
        council=council,
    )

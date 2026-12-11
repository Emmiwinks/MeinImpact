"""Where a tracked action stands, for Mein Impact (#31).

One status per action: running or ended, a petition's signature count,
and for a council decision the deciding body's vote. Served with the news
feed, for every tracked action, so the app matches it on the device like
the news.

A council decision ends when its deciding body reached a final result
(`oparl_outcomes.is_final`); a postponed one runs on, also while its
registry listing is gone between meetings. Every other action ends at its
deadline, when its registry marks it closed, or when it dropped off the
registry listing.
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
    """The deciding body's vote."""

    # Its latest meeting on the paper took place
    met: bool
    # That meeting's result as OParl says it; None before it or until set
    result: str | None
    decision_url: str | None


@dataclass(frozen=True, slots=True)
class ImpactStatus:
    ended: bool
    support_count: int | None
    support_goal: int | None
    # Council decisions only
    council: CouncilStatus | None


@dataclass(frozen=True, slots=True)
class StatusFacts:
    """The registry facts of one tracked action that its status needs."""

    kind: str
    active: bool
    status: str
    # For a decision: its next meeting as the registry sync saw it
    closes_on: date | None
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
    return ImpactStatus(
        ended=(
            not facts.active
            or facts.status == ListingStatus.CLOSED.value
            or deadline_passed
        ),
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
    decided = CouncilOutcome(steps=tuple(steps), decision_url=decision_url).decided
    vote = decided
    if vote is None:
        held = [
            s
            for s in steps
            if s.deciding and (s.result is not None or s.meeting_on < today)
        ]
        vote = held[-1] if held else None
    if vote is not None:
        council = CouncilStatus(met=True, result=vote.result, decision_url=decision_url)
    else:
        # Not read from OParl yet (then the registry's meeting day tells), or
        # no deciding meeting held so far
        met = not any(s.deciding for s in steps) and (
            facts.closes_on is not None and facts.closes_on < today
        )
        council = CouncilStatus(met=met, result=None, decision_url=decision_url)
    return ImpactStatus(
        ended=decided is not None,
        support_count=None,
        support_goal=None,
        council=council,
    )

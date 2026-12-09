"""Letter drafting inputs shared by the API and the draft service."""

from enum import StrEnum


class LetterStance(StrEnum):
    """The stance the user picked for a letter, on a five-step scale.

    Political preference data: it only shapes the prompt and is never
    logged or stored server-side.
    """

    STRONGLY_AGAINST = "strongly_against"
    AGAINST = "against"
    OPEN = "open"
    FOR = "for"
    STRONGLY_FOR = "strongly_for"

"""Policy Question: what someone wants to find in the Policy."""

from dataclasses import dataclass
from typing import override

from claims_handling.domain.errors import InvalidInput
from claims_handling.domain.policy_passage import PolicyTopic

_MAX_CHARACTERS = 1_000


@dataclass(kw_only=True)
class InvalidPolicyQuestionError(InvalidInput):
    """The question is blank or too long. It may be a model's words: never repeated."""

    characters: int

    @override
    def __str__(self) -> str:
        return (
            f"a question has 1 to {_MAX_CHARACTERS} characters, not {self.characters}"
        )


class UnknownPolicyTopicError(InvalidInput):
    """No topic has that name; it may be a model's words, so it isn't repeated."""

    @override
    def __str__(self) -> str:
        return f"a topic is one of: {', '.join(PolicyTopic)}"


@dataclass(frozen=True, slots=True, kw_only=True)
class PolicyQuestion:
    """A question in plain words, and the one topic to look in, if there is one."""

    text: str
    topic: PolicyTopic | None = None

    def __post_init__(self) -> None:
        """Refuse what no search could answer, before it costs one."""
        characters = len(self.text.strip())
        if not 1 <= characters <= _MAX_CHARACTERS:
            raise InvalidPolicyQuestionError(characters=characters)


def policy_topic_named(name: object) -> PolicyTopic:
    """The topic a caller named.

    Raises:
        UnknownPolicyTopicError: there is none.
    """
    try:
        return PolicyTopic(name)
    except ValueError:
        raise UnknownPolicyTopicError from None

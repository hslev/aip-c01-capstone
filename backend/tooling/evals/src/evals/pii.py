"""Does a Redacted Copy still show a value its Source Record labels as personal?"""

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping

    from contracts.claims_handling.api import FieldKey
    from evals.golden_set import SourceField

# Written in many ways, but always with the same digits.
_NUMBERS = frozenset({"PHONE", "NFIP_POLICY_NUMBER"})
# A state's two letters are also a word in small ones: "in", "or", "me".
_LONGEST_CODE = 2
_SHORTEST_TOKEN = 4


@dataclass(frozen=True, slots=True, kw_only=True)
class Leaks:
    """The fields whose value is still there."""

    exact: tuple[FieldKey, ...]
    # Every longer word of it is there but for one character each, as when OCR and
    # the detector read it differently. It may be a coincidence, so only reported.
    near: tuple[FieldKey, ...]


def find_leaks(text: str, fields: Mapping[FieldKey, SourceField]) -> Leaks:
    """Look for the printed form of every labelled value."""
    text = " ".join(text.split())
    words = _tokens(text)
    exact: list[FieldKey] = []
    near: list[FieldKey] = []
    for key, field in fields.items():
        if field.pii is None or field.printed is None:
            continue
        if _shows(text, field.printed) or (
            field.pii in _NUMBERS and _shows_digits(text, field.printed)
        ):
            exact.append(key)
        elif _nearly_shows(words, field.printed):
            near.append(key)
    return Leaks(exact=tuple(exact), near=tuple(near))


def _shows(text: str, printed: str) -> bool:
    # Whole words only: "FL" is also in "FLOOD".
    pattern = rf"(?<!\w){re.escape(' '.join(printed.split()))}(?!\w)"
    flags = re.NOFLAG if len(printed) <= _LONGEST_CODE else re.IGNORECASE
    return re.search(pattern, text, flags) is not None


def _shows_digits(text: str, printed: str) -> bool:
    digits = re.sub(r"\D", "", printed)
    pattern = rf"(?<!\d){r'[\s().-]*'.join(digits)}(?!\d)"
    return re.search(pattern, text) is not None


def _nearly_shows(words: frozenset[str], printed: str) -> bool:
    wanted = [token for token in _tokens(printed) if len(token) >= _SHORTEST_TOKEN]
    return bool(wanted) and all(
        any(_is_one_edit_away(token, word) for word in words) for token in wanted
    )


def _tokens(text: str) -> frozenset[str]:
    return frozenset(re.findall(r"\w+", text.casefold()))


def _is_one_edit_away(one: str, other: str) -> bool:
    """Equal, or one character added, dropped or changed."""
    shorter, longer = sorted((one, other), key=len)
    if len(longer) - len(shorter) > 1:
        return False
    same = next(
        (i for i, (a, b) in enumerate(zip(shorter, longer, strict=False)) if a != b),
        len(shorter),
    )
    skipped = 1 if len(shorter) == len(longer) else 0
    return shorter[same + skipped :] == longer[same + 1 :]

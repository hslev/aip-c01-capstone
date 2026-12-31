"""Reads the Policy's clauses out of its eCFR XML.

Used only when the packed file is generated. The XML has no nesting: a clause's depth
follows from how its label is written, and a paragraph without a label is placed by
hand. Whatever doesn't fit is an error, so a new edition can't be misread in silence.
"""

import re
from dataclasses import dataclass, field
from enum import IntEnum
from io import BytesIO
from typing import TYPE_CHECKING, override
from xml.parsers import expat

from claims_handling.domain import Clause, ClauseId, InvalidInput, LaterParagraph

if TYPE_CHECKING:
    from collections.abc import Mapping

# Which clause each unnumbered paragraph applies to, by its first words; checked by hand
# against the printed form. None: it belongs to no clause and is left out.
UNNUMBERED_PARAGRAPHS: Mapping[str, str | None] = {
    # The preamble and the signature.
    "Please read the policy carefully.": None,
    "In Witness Whereof,": None,
    "Federal Insurance and Mitigation Administration": None,
    # About all of the definitions, though printed after the first.
    "Some definitions are complex": "II",
    "Building does not mean": "II.C.6",
    "We insure against direct physical loss by or from flood to:": "III.A",
    # How to measure the floor in both of the cases before it.
    "The lowest floor level is based on": "III.A.5.b",
    "This coverage does not increase the Coverage A": "III.C.2.a",
    "This policy pays you to comply with": "III.D.1",
    "We will pay you up to $30,000 under this Coverage D": "III.D.2",
    "Under this Coverage D (Increased Cost of Compliance), we": "III.D.5",
    "We do not insure any of the following:": "IV",
    # The mudflow exception to all earth movement.
    "We do, however, pay for losses from mudflow": "V.C",
    # The flood exception to sewer backup, sump overflow and seepage alike.
    "unless there is a flood in the area": "V.D.5",
    # The double deductible.
    "However, when a building under construction": "VI.A",
    "In case of loss to an article that is part of a pair": "VII.A",
    # FEMA's PDF numbers this one VII.B.3; the eCFR, our source, doesn't.
    "The combined coverage payment under the other NFIP": "VII.B.2",
    "This policy cannot be changed, nor": "VII.C",
    "We are not liable for loss that occurs while": "VII.F",
    "In case of a flood loss to insured property, you must:": "VII.G",
    "Options we may, in our sole discretion,": "VII.H",
    "No person or organization, other than you,": "VII.I",
    "You may not abandon to us": "VII.K",
    "We may permit you to keep damaged property": "VII.L",
    "If you and we fail to agree on the actual cash value": "VII.M",
    "Each party will:": "VII.M",
    "You may not sue us to recover money": "VII.O",
    "Whenever we make a payment for a loss": "VII.P",
    "If the policy term ends before the insured building": "VII.Q.1",
    "This policy provides three methods of settling losses:": "VII.R.1",
    "The following loss settlement conditions apply to a single-family "
    "dwelling described in R.1.a": "VII.R.2",
    "The types of property noted below are subject to": "VII.R.4",
    # How to work out the proportion that this clause pays.
    "This proportion is determined as follows:": "VII.R.4.a.2",
    "To determine the amount of insurance required": "VII.R.5",
    "Note: The Coverage D": "VII.R.5",
    "Your policy will not be renewed if:": "VIII.E",
    "If we make a change that broadens your coverage": "IX",
    "This policy and all disputes arising from": "X",
}

_HEADING_TAGS = frozenset({"HD1", "HD2", "HD3"})
_PARAGRAPH_TAGS = frozenset({"P", "FP"})
# The appendix's name in the CFR, and the rules that last changed it.
_IGNORED_TAGS = frozenset({"HEAD", "CITA"})
_TITLES = frozenset(
    {
        "Federal Emergency Management Agency, Federal Insurance and Mitigation "
        "Administration",
        "Standard Flood Insurance Policy",
        "Dwelling Form",
    }
)
_LABEL = re.compile(r"(?:([A-Z]+|[a-z]|\d+)\.|\(([a-z]+|\d+)\))\s+(.+)", re.DOTALL)
_ROMAN = ("i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x")


class _Level(IntEnum):
    """How a label is written, from the outermost clause to the innermost."""

    ARTICLE = 1  # I.
    CAPITAL = 2  # A.
    NUMBER = 3  # 1.
    LETTER = 4  # a.
    BRACKETED_NUMBER = 5  # (1)
    BRACKETED_LETTER = 6  # (a)
    BRACKETED_ROMAN = 7  # (i)


@dataclass(kw_only=True)
class UnreadablePolicyError(InvalidInput):
    """The XML isn't laid out as this reader knows it; the Policy is public text."""

    problem: str
    paragraph: str = ""

    @override
    def __str__(self) -> str:
        return f"{self.problem}: {self.paragraph[:80]!r}"


@dataclass(slots=True, kw_only=True)
class _Draft:
    id: str
    headings: tuple[str, ...]
    opening: list[str] = field(default_factory=list)
    later: list[LaterParagraph] = field(default_factory=list)


def _blocks(xml: bytes) -> list[tuple[str, str]]:
    """Each heading and paragraph: its tag, and its text on one line."""
    blocks: list[tuple[str, str]] = []
    open_block: list[str] = []
    known = _HEADING_TAGS | _PARAGRAPH_TAGS | _IGNORED_TAGS

    def start(tag: str, _attributes: dict[str, str]) -> None:
        if tag in known:
            open_block.clear()
        elif tag not in {"DIV9", "I"}:
            raise UnreadablePolicyError(problem="unknown tag", paragraph=tag)

    def end(tag: str) -> None:
        if tag in known:
            blocks.append((tag, " ".join("".join(open_block).split())))

    parser = expat.ParserCreate()
    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.CharacterDataHandler = open_block.append
    try:
        parser.ParseFile(BytesIO(xml))
    except expat.ExpatError as error:
        raise UnreadablePolicyError(problem="not XML") from error
    return [(tag, text) for tag, text in blocks if tag not in _IGNORED_TAGS]


def _level(tag: str, dotted: str | None, bracketed: str | None) -> tuple[_Level, ...]:
    """The levels a label may stand for; only its neighbours tell "(i)" apart."""
    label = dotted or bracketed or ""
    if tag == "HD1":
        return (_Level.ARTICLE,)
    if dotted is not None:
        if label.isdigit():
            return (_Level.NUMBER,)
        return (_Level.CAPITAL,) if label.isupper() else (_Level.LETTER,)
    if label.isdigit():
        return (_Level.BRACKETED_NUMBER,)
    return (_Level.BRACKETED_LETTER, _Level.BRACKETED_ROMAN)


def _place(level: _Level, label: str) -> int:
    """Which one in its list a label is, from 1; 0 if it can't be at this level."""
    if level in {_Level.ARTICLE, _Level.BRACKETED_ROMAN}:
        numeral = label.lower()
        return _ROMAN.index(numeral) + 1 if numeral in _ROMAN else 0
    if label.isdigit():
        return int(label)
    return ord(label.lower()) - ord("a") + 1 if len(label) == 1 else 0


class _Reader:
    """Follows the numbering from clause to clause."""

    def __init__(self, unnumbered: Mapping[str, str | None]) -> None:
        self._unnumbered = unnumbered
        self._unused = set(unnumbered)
        self._path: list[tuple[_Level, str]] = []
        self._drafts: dict[str, _Draft] = {}
        self._last = ""

    def heading(self, tag: str, text: str) -> None:
        if not self._path and text in _TITLES:
            return
        match = _LABEL.fullmatch(text)
        if match is None:
            raise UnreadablePolicyError(
                problem="heading without a label", paragraph=text
            )
        self._open(tag, match, heading=text)

    def paragraph(self, text: str) -> None:
        match = _LABEL.fullmatch(text)
        if match is not None:
            self._open("P", match).opening.append(match[3])
            return
        first_words = [words for words in self._unnumbered if text.startswith(words)]
        if len(first_words) != 1 or first_words[0] not in self._unused:
            raise UnreadablePolicyError(
                problem="unnumbered paragraph not listed exactly once", paragraph=text
            )
        self._unused.remove(first_words[0])
        owner = self._unnumbered[first_words[0]]
        if owner is not None:
            self._attach(owner, text)

    def clauses(self) -> tuple[Clause, ...]:
        if self._unused:
            raise UnreadablePolicyError(
                problem="listed paragraph not found", paragraph=min(self._unused)
            )
        return tuple(
            Clause(
                id=ClauseId(draft.id),
                headings=draft.headings,
                opening="\n".join(draft.opening),
                later=tuple(draft.later),
            )
            for draft in self._drafts.values()
        )

    def _attach(self, owner: str, text: str) -> None:
        if owner != self._last and not self._last.startswith(f"{owner}."):
            raise UnreadablePolicyError(
                problem=f"not printed within {owner}", paragraph=text
            )
        draft = self._drafts[owner]
        if owner == self._last:
            draft.opening.append(text)
        else:
            draft.later.append(LaterParagraph(after=ClauseId(self._last), text=text))

    def _open(self, tag: str, match: re.Match[str], heading: str = "") -> _Draft:
        label = match[1] or match[2]
        for level in _level(tag, match[1], match[2]):
            outer = [step for step in self._path if step[0] < level]
            previous = next((name for at, name in self._path if at == level), None)
            expected = 1 if previous is None else _place(level, previous) + 1
            if _place(level, label) == expected:
                break
        else:
            raise UnreadablePolicyError(
                problem="label out of order", paragraph=match[0]
            )
        parent = self._drafts.get(".".join(name for _, name in outer))
        self._path = [*outer, (level, label)]
        self._last = ".".join(name for _, name in self._path)
        if self._last in self._drafts or (parent is None and level != _Level.ARTICLE):
            raise UnreadablePolicyError(
                problem="clause out of place", paragraph=match[0]
            )
        headings = parent.headings if parent else ()
        draft = _Draft(
            id=self._last, headings=(*headings, heading) if heading else headings
        )
        self._drafts[self._last] = draft
        return draft


def read_clauses(
    xml: bytes, unnumbered: Mapping[str, str | None] = UNNUMBERED_PARAGRAPHS
) -> tuple[Clause, ...]:
    """Every clause of the Policy, in print order.

    Raises:
        UnreadablePolicyError: a tag, a label or an unnumbered paragraph isn't where
            this reader expects it, or ``unnumbered`` names one that isn't there.
    """
    reader = _Reader(unnumbered)
    for tag, text in _blocks(xml):
        if tag in _HEADING_TAGS:
            reader.heading(tag, text)
        else:
            reader.paragraph(text)
    return reader.clauses()

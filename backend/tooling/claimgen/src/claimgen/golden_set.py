"""The plan of the golden set, and the Source Records made by it."""

from random import Random
from typing import TYPE_CHECKING

from claimgen import defects
from claimgen.source_record import SourceRecord
from claimgen.truth import true_fields

if TYPE_CHECKING:
    from collections.abc import Callable

    from claimgen.anchors import Anchors
    from claimgen.source_record import Defect, Layout, Noise
    from claimgen.truth import Fields

    type _Spoil = Callable[[Fields, Random], tuple[Fields, Defect]]

_LAYOUTS: tuple[Layout, ...] = ("typed", "handwritten", "shifted")
_NOISES: tuple[Noise, ...] = ("none", "light", "heavy")
_CASES_PER_CELL = 4

# Which case has which defect. Every other case is clean. The ones that are hard to
# see stay off the noisiest pages, so that a miss is the defect's and not the scan's.
_DEFECTS: dict[int, _Spoil] = {
    4: lambda fields, _: defects.swap_for_an_invoice(fields),
    5: defects.misadd,
    8: lambda fields, _: defects.say_the_date(fields),
    9: lambda fields, _: defects.leave_out("net_amount_claimed", fields),
    13: lambda fields, _: defects.doubt_an_amount(fields),
    14: defects.sign_too_early,
    18: defects.claim_above_coverage,
    25: lambda _, __: defects.leave_unsigned(),
    28: lambda fields, _: defects.leave_out("policy_number", fields),
}
# The second reports the loss of the first, on a page that looks different.
_DUPLICATES = {29: 17, 36: 2}
# One per cell. Six defects, and both halves of one Likely Duplicate.
SMOKE_IDS = tuple(f"pol-{case:03}" for case in (4, 5, 9, 13, 17, 21, 25, 29, 33))


def golden_set(anchors: Anchors, seed: int) -> tuple[SourceRecord, ...]:
    """All 36 Source Records; the same anchors and seed give the same bytes."""
    unused = iter(anchors.anchors)
    clean: dict[int, tuple[str, Fields]] = {}
    records = []
    cells = [(layout, noise) for layout in _LAYOUTS for noise in _NOISES]
    for index in range(len(cells) * _CASES_PER_CELL):
        case, (layout, noise) = index + 1, cells[index // _CASES_PER_CELL]
        # A case of its own, so adding a draw to one doesn't change the others.
        random = Random(f"{seed}:{case}")  # noqa: S311 -- fictional data, not secrets (expires 2027-12-31)
        defect: Defect | None = None
        if case in _DUPLICATES:
            original = _DUPLICATES[case]
            anchor_id, fields = clean[original]
            changed, defect = defects.report_again(f"pol-{original:03}", fields, random)
            fields = fields | changed
        else:
            anchor = next(unused)
            anchor_id, fields = anchor.id, true_fields(anchor, random)
            clean[case] = anchor_id, fields
            if case in _DEFECTS:
                changed, defect = _DEFECTS[case](fields, random)
                fields = fields | changed
        is_decoy = defect is not None and defect.kind == "decoy"
        records.append(
            SourceRecord(
                id=f"pol-{case:03}",
                document_kind="decoy" if is_decoy else "proof_of_loss",
                layout=layout,
                noise=noise,
                defect=defect,
                nfip_anchor_id=anchor_id,
                fields=fields,
            )
        )
    return tuple(records)


__all__ = ["SMOKE_IDS", "golden_set"]

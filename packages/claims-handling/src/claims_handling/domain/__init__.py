from dataclasses import dataclass


@dataclass(frozen=True)
class Settlement:
    claim_id: str
    amount_cents: int

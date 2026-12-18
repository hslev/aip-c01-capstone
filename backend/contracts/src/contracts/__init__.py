from typing import TypedDict


class ClaimSettled(TypedDict):
    claim_id: str
    amount_cents: int

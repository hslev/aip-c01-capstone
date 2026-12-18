from contracts import ClaimSettled

from claims_handling.domain import Settlement


class InMemoryPublisher:
    def __init__(self) -> None:
        self.sent: list[ClaimSettled] = []

    async def publish(self, settlement: Settlement) -> None:
        self.sent.append(ClaimSettled(claim_id=settlement.claim_id, amount_cents=settlement.amount_cents))

from typing import Protocol

from claims_handling.domain import Settlement


class SettlementPublisher(Protocol):
    async def publish(self, settlement: Settlement) -> None: ...


async def settle(claim_id: str, amount_cents: int, publisher: SettlementPublisher) -> Settlement:
    s = Settlement(claim_id, amount_cents)
    await publisher.publish(s)
    return s

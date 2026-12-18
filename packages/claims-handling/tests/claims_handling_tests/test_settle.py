import asyncio

from claims_handling.adapters import InMemoryPublisher
from claims_handling.application import settle


def test_settle_publishes():
    p = InMemoryPublisher()
    asyncio.run(settle("c1", 5, p))
    assert p.sent == [{"claim_id": "c1", "amount_cents": 5}]

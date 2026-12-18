from capstone_platform import run_handler

from claims_handling.adapters import InMemoryPublisher
from claims_handling.application import settle


def handler(event, _context):
    s = run_handler(settle(event["claim_id"], event["amount_cents"], InMemoryPublisher()))
    return {"claim_id": s.claim_id}

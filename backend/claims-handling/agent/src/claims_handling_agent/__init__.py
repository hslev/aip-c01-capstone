import attrs  # stand-in for strands-agents
from capstone_platform import run_handler
from claims_handling.adapters import InMemoryPublisher
from claims_handling.application import settle


@attrs.define
class SettleTool:
    def __call__(self, claim_id: str) -> str:
        return run_handler(settle(claim_id, 0, InMemoryPublisher())).claim_id

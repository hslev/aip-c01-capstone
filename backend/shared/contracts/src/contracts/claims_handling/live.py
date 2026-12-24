"""What the site's WebSocket says to a signed-in Adjuster (#100, #119).

A signal and no more: the page asks the REST API for whatever it shows. So nothing a
document says, and nobody's name, ever travels over the socket.
"""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from contracts.claims_handling.api import ClaimState

# The WebSocket subprotocol. The browser asks for it, followed by its ID token as a
# second one, because it can't set any other header; the server answers with this
# one only.
SUBPROTOCOL = "capstone.v1"


class ClaimChangedV1(BaseModel):
    """A Claim assigned to the receiver has reached another state."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    type: Literal["claim.changed"]
    claim_id: UUID
    state: ClaimState

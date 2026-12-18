from claims_handling.entrypoints import handler


def test_handler_settles():
    assert handler({"claim_id": "c1", "amount_cents": 100}, None) == {"claim_id": "c1"}

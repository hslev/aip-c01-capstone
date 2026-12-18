from claims_handling_intake import handler


def test_handler_settles():
    assert handler({"claim_id": "c1", "amount_cents": 100}, None) == {"claim_id": "c1"}

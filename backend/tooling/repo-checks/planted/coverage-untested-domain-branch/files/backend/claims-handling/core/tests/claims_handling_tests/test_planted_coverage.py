from claims_handling.domain.planted import planted_rule


def test_planted_rule_only_on_one_side() -> None:
    assert planted_rule(True) == "tested"

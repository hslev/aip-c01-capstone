from claims_handling_agent import SettleTool


def test_tool():
    assert SettleTool()("c9") == "c9"

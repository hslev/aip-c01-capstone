import socket


def test_planted_unit_test_reaching_off_box() -> None:
    # 192.0.2.0/24 is TEST-NET-1 (RFC 5737): never routed, so no real traffic.
    with socket.create_connection(("192.0.2.1", 443), timeout=0.1):
        pass

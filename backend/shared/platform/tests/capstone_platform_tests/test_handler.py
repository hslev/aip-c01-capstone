from capstone_platform import run_handler


async def _two():
    return 2


def test_run_handler():
    assert run_handler(_two()) == 2

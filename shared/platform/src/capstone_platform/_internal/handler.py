import asyncio

_loop = asyncio.new_event_loop()


def run_handler(coro):
    """Sync Lambda handler helper that reuses one event loop."""
    return _loop.run_until_complete(coro)

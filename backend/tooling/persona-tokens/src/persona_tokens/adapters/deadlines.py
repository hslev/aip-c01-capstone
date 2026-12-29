"""How long either AWS service may take."""

from botocore.config import Config

# Two calls, each tried twice, stay below the function's 25 s.
DEADLINES = Config(connect_timeout=1, read_timeout=4, retries={"total_max_attempts": 2})

"""The Data API's errors in the words of the ports."""

from contextlib import contextmanager
from typing import TYPE_CHECKING

from capstone_platform.data_api import (
    DataApiError,
    DatabaseResumingError,
    DatabaseUnavailableError,
)
from claims_handling.application import ClaimsStoreFailedError, ClaimsUnavailableError

if TYPE_CHECKING:
    from collections.abc import Generator

_DEPENDENCY = "aurora"


@contextmanager
def translated() -> Generator[None]:
    """Turn the Data API's errors into the ports' own, by what they mean to a caller."""
    try:
        yield
    except (DatabaseResumingError, DatabaseUnavailableError) as error:
        raise ClaimsUnavailableError(dependency=_DEPENDENCY) from error
    except DataApiError as error:
        raise ClaimsStoreFailedError(dependency=_DEPENDENCY) from error

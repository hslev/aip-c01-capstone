"""``contracts`` holds what crosses a context's edge, and says what it tolerates."""

import importlib
import pkgutil

import pytest
from pydantic import BaseModel

import contracts
from contracts import EVENT_SCHEMAS

MODULES = [
    info.name
    for info in pkgutil.walk_packages(contracts.__path__, "contracts.")
    if not info.ispkg
]


def _models(module: str) -> list[type[BaseModel]]:
    return [
        value
        for value in vars(importlib.import_module(module)).values()
        if isinstance(value, type)
        and issubclass(value, BaseModel)
        and value.__module__ == module
    ]


@pytest.mark.parametrize("module", MODULES)
def test_every_module_is_a_registered_event_or_a_public_api(module: str) -> None:
    """Anything else here would be a shared kernel growing between the contexts."""
    is_public_api = module.count(".") == 2 and module.endswith(".api")  # noqa: PLR2004 -- contracts.<context>.api (expires 2027-12-31)
    is_event = any(model in EVENT_SCHEMAS.values() for model in _models(module))

    assert is_public_api or is_event


@pytest.mark.parametrize("module", MODULES)
def test_only_requests_forbid_unknown_keys(module: str) -> None:
    """A client's typo must fail; a newer producer's added field must not."""
    policies = {
        model.__name__: model.model_config.get("extra") for model in _models(module)
    }

    assert policies == {
        name: "forbid" if name.endswith("Request") else "ignore" for name in policies
    }

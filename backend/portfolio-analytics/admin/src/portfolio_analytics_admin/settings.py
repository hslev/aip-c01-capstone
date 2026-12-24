"""CLI settings: which environment to load, and where the files are."""

from pathlib import Path
from typing import Annotated

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

_PACKAGE = Path(__file__).resolve().parents[2]
_REPO = _PACKAGE.parents[2]
_FILE_NAME = "NfipClaimsV3.parquet"

type Name = Annotated[str, Field(pattern=r"^[a-z0-9-]+$")]


class Settings(BaseSettings):
    """Defaults fit the dev environment and this repo; override with ``NFIP_*``.

    The defaults are the ``portfolio-analytics`` stack's own, so the two find
    each other by naming convention, without a lookup.
    """

    model_config = SettingsConfigDict(env_prefix="NFIP_", frozen=True, extra="ignore")

    project: Name = "aip-c01-capstone"
    environment: Name = "dev"
    region: Name = "us-east-1"
    workgroup: Name = "portfolio"
    # git-ignored: whatever FEMA serves now.
    download: Path = _REPO / ".data" / _FILE_NAME
    # In Git LFS: the pinned refresh, which `load` uploads.
    tracked: Path = _PACKAGE / "data" / _FILE_NAME
    pin_file: Path = Path(__file__).with_name("nfip_pin.json")
    sample: Path = _PACKAGE / "tests" / "data" / "nfip_sample.parquet"


__all__ = ["Settings"]

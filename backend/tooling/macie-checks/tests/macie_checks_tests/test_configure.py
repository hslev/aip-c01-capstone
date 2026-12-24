"""Daily discovery reads the intake bucket only, and looks for our data (#105, #120)."""

from typing import TYPE_CHECKING

import pytest

from macie_checks.cli import main

from .conftest import INTAKE, OTHERS

if TYPE_CHECKING:
    from types_boto3_s3 import S3Client

    from .macie_api import MacieApi

pytestmark = pytest.mark.usefixtures("s3")

IDENTIFIER = "identifier-1"
# From the ticket, in the names Macie's guide gives them.
MANAGED = {
    "NAME",
    "ADDRESS",
    "PHONE_NUMBER",
    "BANK_ACCOUNT_NUMBER",
    "USA_SOCIAL_SECURITY_NUMBER",
}


def _configure(*flags: str, bucket: str = INTAKE) -> int:
    return main(
        [
            "configure",
            f"--bucket={bucket}",
            f"--policy-number-identifier={IDENTIFIER}",
            *flags,
        ]
    )


@pytest.mark.parametrize("settings_exist", [True, False])
def test_discovery_reads_only_the_intake_bucket_and_looks_for_our_data(
    macie: MacieApi, *, settings_exist: bool
) -> None:
    """Also on the first run, when Macie may have no settings to change yet."""
    macie.settings_exist = settings_exist

    assert _configure() == 0

    assert macie.discovery == "ENABLED"
    assert sorted(macie.excluded) == OTHERS
    includes = macie.template["includes"]
    assert set(includes["managedDataIdentifierIds"]) == MANAGED
    assert includes["customDataIdentifierIds"] == [IDENTIFIER]


def test_running_it_again_changes_nothing(macie: MacieApi) -> None:
    """Every deploy runs it."""
    _configure()
    macie.writes.clear()

    assert _configure() == 0

    assert macie.writes == []


def test_a_bucket_created_later_is_excluded_by_the_next_run(
    macie: MacieApi, s3: S3Client
) -> None:
    """Macie includes every new bucket by itself, and bills for reading it."""
    _configure()
    s3.create_bucket(Bucket="test-new")

    assert _configure("--check") == 1
    assert _configure() == 0

    assert "test-new" in macie.excluded
    assert _configure("--check") == 0


def _turn_off(macie: MacieApi) -> None:
    macie.discovery = "DISABLED"


def _exclude_intake(macie: MacieApi) -> None:
    macie.excluded.append(INTAKE)


def _forget_the_identifier(macie: MacieApi) -> None:
    macie.template["includes"]["customDataIdentifierIds"] = []


def _ignore_names(macie: MacieApi) -> None:
    macie.template["excludes"] = {"managedDataIdentifierIds": ["NAME"]}


def _allow_something(macie: MacieApi) -> None:
    macie.template["includes"]["allowListIds"] = ["allow-list-1"]


@pytest.mark.parametrize(
    "drift",
    [
        _turn_off,
        _exclude_intake,
        _forget_the_identifier,
        _ignore_names,
        _allow_something,
    ],
)
def test_check_reports_drift_and_leaves_it(
    macie: MacieApi, capsys: pytest.CaptureFixture[str], drift: object
) -> None:
    """Each of these would make Macie miss personal data in silence."""
    assert callable(drift)
    _configure()
    drift(macie)
    macie.writes.clear()
    capsys.readouterr()

    assert _configure("--check") == 1

    assert macie.writes == []
    assert capsys.readouterr().out
    assert _configure() == 0
    assert _configure("--check") == 0


def test_the_output_names_no_bucket(
    macie: MacieApi, capsys: pytest.CaptureFixture[str]
) -> None:
    """CI's log is public, and a bucket's name can hold the account id."""
    assert _configure("--check") == 1
    assert _configure() == 0

    printed = capsys.readouterr()
    assert not any(name in printed.out + printed.err for name in macie.excluded)


def test_a_paused_macie_stays_as_it_is_and_the_deploy_goes_on(
    macie: MacieApi, capsys: pytest.CaptureFixture[str]
) -> None:
    """cost-guard paused it at the budget cap; only its reset turns it on."""
    macie.session = "PAUSED"

    assert _configure() == 0

    assert macie.writes == []
    assert "cost-guard:reset" in capsys.readouterr().out


def test_check_does_not_vouch_for_a_paused_macie(macie: MacieApi) -> None:
    """Nothing was compared, so it can't say that all is well."""
    macie.session = "PAUSED"

    assert _configure("--check") == 1


def test_a_wrong_bucket_name_changes_nothing(
    macie: MacieApi, capsys: pytest.CaptureFixture[str]
) -> None:
    """Otherwise every bucket would be excluded, the intake bucket too."""
    assert _configure(bucket="test-typo") == 1

    assert macie.writes == []
    assert "Region" in capsys.readouterr().err


def test_without_macie_it_says_which_stack_is_missing(
    macie: MacieApi, capsys: pytest.CaptureFixture[str]
) -> None:
    """The likeliest first failure must name the fix, not show a traceback."""
    macie.session = "NOT_ENABLED"

    assert _configure() == 1

    assert "foundation" in capsys.readouterr().err

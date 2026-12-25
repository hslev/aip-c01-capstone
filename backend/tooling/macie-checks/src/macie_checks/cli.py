"""``macie-checks``: what Macie reads every day, and a check of the redacted copies.

Run it as ``mise run //infra:macie:configure`` (CI does, after applying
claims-handling) or ``//infra:macie:verify-redacted`` (by hand, after a full Eval
Run). Both take the bucket and the identifier from claims-handling's outputs.
"""

import argparse
import sys

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from macie_checks.discovery import DiscoverySettings, NotApplicableError
from macie_checks.redacted_copies import NotVerifiedError, RedactedCopyCheck
from macie_checks.session import session_status

_PAUSED = (
    "Macie is paused, so nothing was {verb}. cost-guard does that at the budget cap; "
    "after mise run //infra:cost-guard:reset, run this again."
)
_UNSEEN_OTHERS = (
    "other buckets that Macie can't see: {count}. It doesn't read them, and can't be "
    "told to leave them out. A new one shows up within minutes: then run this again."
)
_UNSEEN_INTAKE = (
    "Macie can't see the intake bucket, so nothing in it is being checked. That is "
    "normal for some minutes after Macie is turned on or the bucket is made: run this "
    "again later. If it stays so, look at the bucket's policy."
)


def _arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="macie-checks", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    configure = commands.add_parser(
        "configure", help="point automated discovery at the intake bucket only"
    )
    configure.add_argument(
        "--check", action="store_true", help="only report drift; exit 1 if there is any"
    )
    verify = commands.add_parser(
        "verify-redacted", help="look for personal data in every redacted copy"
    )
    verify.add_argument("--poll-seconds", type=float, default=30)
    verify.add_argument("--settle-seconds", type=float, default=30)
    verify.add_argument("--timeout-seconds", type=float, default=3600)
    for command in (configure, verify):
        command.add_argument("--bucket", required=True, help="the intake bucket")
        command.add_argument(
            "--policy-number-identifier",
            required=True,
            metavar="ID",
            help="Macie's id for our policy-number format",
        )
    return parser.parse_args(argv)


def _say(text: str, *, error: bool = False) -> None:
    # CLI output, as where T201 is suppressed; Ruff doesn't report it with this `file`.
    print(text, file=sys.stderr if error else sys.stdout)


def _configure(arguments: argparse.Namespace, session: boto3.session.Session) -> int:
    settings = DiscoverySettings(
        macie=session.client("macie2"),
        s3=session.client("s3"),
        bucket=arguments.bucket,
        policy_number_identifier=arguments.policy_number_identifier,
    )
    found = settings.drift() if arguments.check else settings.apply()
    for difference in found.differences:
        _say(f"{'drift' if arguments.check else 'changed'}: {difference}")
    if found.unseen_others:
        _say(_UNSEEN_OTHERS.format(count=found.unseen_others))
    if not found.is_intake_seen:
        _say(_UNSEEN_INTAKE, error=True)
    is_right = not found.differences and found.is_intake_seen
    if is_right:
        _say("Macie's automated discovery is as it should be.")
    # A deploy goes on: right after Macie is turned on, its list is still empty.
    return 1 if arguments.check and not is_right else 0


def _verify(arguments: argparse.Namespace, session: boto3.session.Session) -> int:
    check = RedactedCopyCheck(
        macie=session.client("macie2"),
        s3=session.client("s3"),
        account_id=session.client("sts").get_caller_identity()["Account"],
        bucket=arguments.bucket,
        policy_number_identifier=arguments.policy_number_identifier,
        poll_seconds=arguments.poll_seconds,
        settle_seconds=arguments.settle_seconds,
        timeout_seconds=arguments.timeout_seconds,
    )
    count, findings = check.run()
    for finding in findings:
        _say(finding)
    if findings:
        _say(f"{len(findings)} findings in {count} redacted copies", error=True)
        return 1
    _say(f"Macie found no personal data in {count} redacted copies.")
    return 0


def main(argv: list[str] | None = None) -> int:
    """Run one task; 1 if there is drift, a finding, or no answer."""
    arguments = _arguments(argv)
    session = boto3.session.Session()
    verifying = arguments.command == "verify-redacted"
    try:
        status = session_status(session.client("macie2"))
        if status == "NOT_ENABLED":
            _say("Macie is off: apply the foundation stack first", error=True)
            return 1
        if status == "PAUSED":
            _say(_PAUSED.format(verb="checked" if verifying else "changed"))
            # A deploy goes on without it; a check has no answer to give.
            return 1 if verifying or arguments.check else 0
        return (
            _verify(arguments, session) if verifying else _configure(arguments, session)
        )
    except (BotoCoreError, ClientError, NotApplicableError, NotVerifiedError) as error:
        _say(str(error), error=True)
        return 1

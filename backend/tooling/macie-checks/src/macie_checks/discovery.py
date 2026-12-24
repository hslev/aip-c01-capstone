"""Macie's automated discovery: a sample of the intake bucket, every day (#105).

Macie knows only a list of buckets to leave out, so a bucket created later is read
until the next run excludes it.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from macie_checks.session import MANAGED_IDENTIFIERS

if TYPE_CHECKING:
    from types_boto3_macie2 import Macie2Client
    from types_boto3_s3 import S3Client


class NotApplicableError(Exception):
    """The settings can't be right for this account; nothing was changed."""


@dataclass(frozen=True, slots=True, kw_only=True)
class DiscoverySettings:
    """The settings we want, and the account they are for."""

    macie: Macie2Client
    s3: S3Client
    bucket: str
    policy_number_identifier: str

    def drift(self) -> list[str]:
        """What differs from the settings we want; changes nothing."""
        return self._bring_in_line(change=False)

    def apply(self) -> list[str]:
        """Change what differs, and say what that was."""
        return self._bring_in_line(change=True)

    def _bring_in_line(self, *, change: bool) -> list[str]:
        others = self._other_buckets()
        current = self.macie.get_automated_discovery_configuration()
        differences: list[str] = []
        if current.get("status") != "ENABLED":
            differences.append("automated discovery is off")
        # With ids to work on, discovery is turned on last, already set up.
        if change and differences and not current.get("classificationScopeId"):
            self.macie.update_automated_discovery_configuration(status="ENABLED")
            current = self.macie.get_automated_discovery_configuration()

        scope = current.get("classificationScopeId")
        template = current.get("sensitivityInspectionTemplateId")
        if scope and template:
            differences += self._scope(scope, others, change=change)
            differences += self._template(template, change=change)
        elif change:
            message = "Macie has no discovery settings to change yet: run this again"
            raise NotApplicableError(message)

        if change and current.get("status") != "ENABLED":
            self.macie.update_automated_discovery_configuration(status="ENABLED")
        return differences

    def _other_buckets(self) -> set[str]:
        """Every bucket of the Region but ours. Macie sees no other Region's."""
        pages = self.s3.get_paginator("list_buckets").paginate(
            BucketRegion=self.s3.meta.region_name
        )
        names = {
            bucket.get("Name", "")
            for page in pages
            for bucket in page.get("Buckets", [])
        }
        if self.bucket not in names:
            message = f"the intake bucket isn't in Region {self.s3.meta.region_name}"
            raise NotApplicableError(message)
        return names - {self.bucket}

    def _scope(self, scope: str, others: set[str], *, change: bool) -> list[str]:
        response = self.macie.get_classification_scope(id=scope)
        excluded = set(response.get("s3", {"excludes": {}})["excludes"]["bucketNames"])
        if excluded == others:
            return []
        if change:
            self.macie.update_classification_scope(
                id=scope,
                s3={
                    "excludes": {"bucketNames": sorted(others), "operation": "REPLACE"}
                },
            )
        # Counts only: CI's log is public, and a name can hold the account id.
        return [
            f"buckets that Macie should leave out but reads: {len(others - excluded)}; "
            f"left out without need: {len(excluded - others)}"
        ]

    def _template(self, template: str, *, change: bool) -> list[str]:
        response = self.macie.get_sensitivity_inspection_template(id=template)
        includes = response.get("includes") or {}
        excludes = response.get("excludes") or {}
        if (
            set(includes.get("managedDataIdentifierIds") or []) == MANAGED_IDENTIFIERS
            and includes.get("customDataIdentifierIds")
            == [self.policy_number_identifier]
            and not bool(includes.get("allowListIds"))
            and not bool(excludes.get("managedDataIdentifierIds"))
        ):
            return []
        if change:
            self.macie.update_sensitivity_inspection_template(
                id=template,
                includes={
                    "managedDataIdentifierIds": sorted(MANAGED_IDENTIFIERS),
                    "customDataIdentifierIds": [self.policy_number_identifier],
                    "allowListIds": [],
                },
                excludes={"managedDataIdentifierIds": []},
            )
        return ["Macie looks for other kinds of data than we want"]

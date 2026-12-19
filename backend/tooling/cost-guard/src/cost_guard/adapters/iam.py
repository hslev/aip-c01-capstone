"""IAM over plain boto3: sync client inside, async ports outside (#23)."""

import asyncio
from dataclasses import dataclass
from typing import TYPE_CHECKING

from botocore.exceptions import BotoCoreError, ClientError

from cost_guard.application import DenyBlockedError, UpstreamError

if TYPE_CHECKING:
    from collections.abc import Callable

    from types_boto3_iam import IAMClient

# The inline deny cost-guard wrote before #63. It may no longer delete it, so a
# role still carrying it is reported on reset, never claimed released.
_LEGACY_POLICY_NAME = "cost-guard-deny-all"
# AWS-managed service-linked roles can't take our policy or tags.
_SERVICE_LINKED_PATH = "/aws-service-role/"


@dataclass(frozen=True, slots=True, kw_only=True)
class IamRoles:
    """Implements ``RoleDirectory`` and ``DenyPolicy`` with one IAM client.

    The deny is the bootstrap stack's managed deny-all policy, ``deny_policy_arn``;
    the guard's IAM rights name only that ARN. ``limit`` bounds concurrent IAM
    calls; it must not exceed the executor's workers or the client's
    ``max_pool_connections``.
    """

    client: IAMClient
    tag_key: str
    tag_value: str
    deny_policy_arn: str
    # Marks a denied role (value "true"), so a person can see why it is denied.
    denied_tag_key: str
    limit: asyncio.Semaphore

    async def list_project_roles(self) -> list[str]:
        """Names of roles tagged ``tag_key=tag_value``."""
        names = await self._names_of_all_roles()
        async with asyncio.TaskGroup() as tg:
            tagged = {
                name: tg.create_task(self._is_project_role(name)) for name in names
            }
        return [name for name, task in tagged.items() if task.result()]

    async def attach(self, role: str) -> None:
        """Attach the deny policy, then mark the role; both are idempotent.

        Attach first, so a role the deny can't reach (quota full) is never
        marked as denied. A mark that fails after the attach is retried with it.

        Raises:
            UpstreamError: IAM refused or failed a call.
            DenyBlockedError: the role is at its managed-policy quota.
        """

        def attach() -> None:
            try:
                self.client.attach_role_policy(
                    RoleName=role, PolicyArn=self.deny_policy_arn
                )
            except self.client.exceptions.LimitExceededException as exc:
                raise DenyBlockedError(role=role, reason="policy-quota-full") from exc

        await self._call("AttachRolePolicy", role, attach)
        await self._call(
            "TagRole",
            role,
            lambda: self.client.tag_role(
                RoleName=role, Tags=[{"Key": self.denied_tag_key, "Value": "true"}]
            ),
        )

    async def detach(self, role: str) -> None:
        """Detach the deny policy, then remove the mark; either may be gone.

        Raises:
            UpstreamError: IAM refused or failed a call.
            DenyBlockedError: the role still carries the legacy inline deny; the
                mark stays, as the role is still denied.
        """

        def detach() -> None:
            try:
                self.client.detach_role_policy(
                    RoleName=role, PolicyArn=self.deny_policy_arn
                )
            except self.client.exceptions.NoSuchEntityException:
                return

        await self._call("DetachRolePolicy", role, detach)
        inline = await self._call(
            "ListRolePolicies",
            role,
            lambda: self.client.list_role_policies(RoleName=role)["PolicyNames"],
        )
        if _LEGACY_POLICY_NAME in inline:
            raise DenyBlockedError(role=role, reason="legacy-inline-deny")
        await self._call(
            "UntagRole",
            role,
            lambda: self.client.untag_role(
                RoleName=role, TagKeys=[self.denied_tag_key]
            ),
        )

    async def _names_of_all_roles(self) -> list[str]:
        pages = iter(self.client.get_paginator("list_roles").paginate())
        names: list[str] = []
        # One thread hop per page: each next() is a network call.
        while page := await self._call("ListRoles", None, lambda: next(pages, None)):
            names.extend(
                r["RoleName"]
                for r in page["Roles"]
                if not r["Path"].startswith(_SERVICE_LINKED_PATH)
            )
        return names

    async def _is_project_role(self, role: str) -> bool:
        response = await self._call(
            "ListRoleTags", role, lambda: self.client.list_role_tags(RoleName=role)
        )
        return any(
            tag["Key"] == self.tag_key and tag["Value"] == self.tag_value
            for tag in response["Tags"]
        )

    async def _call[T](
        self, operation: str, role: str | None, fn: Callable[[], T]
    ) -> T:
        async with self.limit:
            try:
                return await asyncio.to_thread(fn)
            except (ClientError, BotoCoreError) as exc:
                raise UpstreamError(
                    dependency="iam", operation=operation, role=role
                ) from exc

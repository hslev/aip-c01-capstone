"""IAM over plain boto3: sync client inside, async ports outside (#23)."""

import asyncio
import json
from dataclasses import dataclass
from typing import TYPE_CHECKING

from botocore.exceptions import BotoCoreError, ClientError

from cost_guard.application import UpstreamError

if TYPE_CHECKING:
    from collections.abc import Callable

    from types_boto3_iam import IAMClient

# An explicit Deny on everything overrides every Allow the role has.
_DENY_ALL = json.dumps(
    {
        "Version": "2012-10-17",
        "Statement": [{"Effect": "Deny", "Action": "*", "Resource": "*"}],
    }
)
# AWS-managed service-linked roles can't take inline policies or our tags.
_SERVICE_LINKED_PATH = "/aws-service-role/"


@dataclass(frozen=True, slots=True, kw_only=True)
class IamRoles:
    """Implements ``RoleDirectory`` and ``DenyPolicy`` with one IAM client.

    ``limit`` bounds concurrent IAM calls; it must not exceed the executor's
    workers or the client's ``max_pool_connections``.
    """

    client: IAMClient
    tag_key: str
    tag_value: str
    policy_name: str
    # Marks a denied role (value "true"); IAM keeps the deploy role off marked
    # roles, as no IAM condition key names an inline policy.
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
        """Mark the role, then put the deny-all inline policy; both overwrite.

        Mark first, so the deny never exists unprotected.
        """
        await self._call(
            "TagRole",
            role,
            lambda: self.client.tag_role(
                RoleName=role, Tags=[{"Key": self.denied_tag_key, "Value": "true"}]
            ),
        )
        await self._call(
            "PutRolePolicy",
            role,
            lambda: self.client.put_role_policy(
                RoleName=role, PolicyName=self.policy_name, PolicyDocument=_DENY_ALL
            ),
        )

    async def detach(self, role: str) -> None:
        """Delete the deny-all inline policy, then the mark; either may be gone."""

        def delete() -> None:
            try:
                self.client.delete_role_policy(
                    RoleName=role, PolicyName=self.policy_name
                )
            except self.client.exceptions.NoSuchEntityException:
                return

        await self._call("DeleteRolePolicy", role, delete)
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

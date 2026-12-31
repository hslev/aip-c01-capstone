"""The deployed search index under this checkout's search code, and Bedrock's judge."""

import json
import os
import re
import subprocess
import sys
from typing import TYPE_CHECKING, Protocol

import boto3
from botocore.exceptions import BotoCoreError, ClientError
from pydantic import BaseModel, ConfigDict, ValidationError

from evals.aws import parameter, reason
from evals.collect import SiteError
from evals.policy_search.judging import METRICS, SOURCE
from evals.policy_search.recording import JudgeJob, SearchResult

if TYPE_CHECKING:
    from collections.abc import Iterable

JUDGE_MODEL = "amazon.nova-pro-v1:0"

# The pipeline deployable's own command: tooling can't import a deployable.
_SEARCH = (
    sys.executable,
    "-m",
    "claims_handling_pipeline.search_policy_command",
)
# The first search may wait a minute for the database, and tries that twice.
_SEARCHES_S = 900
# The longest that a role assumed from another role may last.
_SESSION_S = 3600
_GOING = frozenset({"InProgress", "Stopping"})


class SearchSite(Protocol):
    """What a run of the suite needs. Every method raises SiteError."""

    def search(self, questions: Iterable[str]) -> tuple[SearchResult, ...]:
        """Search once for each question, in their order."""
        ...

    def start_judge(self, run_id: str, lines: str) -> JudgeJob:
        """Have the judge look at a run's passages."""
        ...

    def judged(self, run_id: str, job: JudgeJob) -> str | None:
        """What the judge wrote, or None while it still works."""
        ...

    def stop_judge(self, job: JudgeJob) -> None:
        """Pay for no more of it."""
        ...


class _Settings(BaseModel):
    """What the claims-handling stack publishes for this suite."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    search_role_arn: str
    search_environment: dict[str, str]
    judge_role_arn: str
    bucket: str


class _Answers(BaseModel):
    results: tuple[SearchResult, ...]


class DeployedSearch:
    """One environment, found through its SSM parameter.

    Raises:
        SiteError: the parameter is missing, or AWS refused to give it.
    """

    def __init__(self, environment: str, *, command: tuple[str, ...] = _SEARCH) -> None:
        """Look the environment up; nothing is searched yet."""
        session = boto3.session.Session()
        self._region = session.region_name
        self._sts = session.client("sts")
        self._bedrock = session.client("bedrock")
        self._s3 = session.client("s3")
        self._environment = environment
        self._command = command
        published = parameter(
            session.client("ssm"), environment, "claims-handling/policy-search-evals"
        )
        try:
            self._settings = _Settings.model_validate_json(published)
        except ValidationError as error:
            message = "the suite's parameter isn't what claims-handling publishes"
            raise SiteError(message) from error

    def search(self, questions: Iterable[str]) -> tuple[SearchResult, ...]:
        """Search in a process that has the search function's rights, and no others."""
        searches = [{"question": question} for question in questions]
        environment = self._search_environment()
        try:
            done = subprocess.run(  # noqa: S603 -- a fixed command; the questions go through stdin (expires 2027-12-31)
                self._command,
                input=json.dumps({"searches": searches}),
                env=environment,
                stdout=subprocess.PIPE,
                text=True,
                timeout=_SEARCHES_S,
                check=True,
            )
            results = _Answers.model_validate_json(done.stdout).results
        except (OSError, subprocess.SubprocessError, ValidationError) as error:
            # Its log is on stderr, above this message.
            message = f"the search command failed ({type(error).__name__})"
            raise SiteError(message) from error
        if len(results) != len(searches):
            message = f"{len(searches)} searches got {len(results)} results"
            raise SiteError(message)
        return results

    def start_judge(self, run_id: str, lines: str) -> JudgeJob:
        """Store the passages, and start the evaluation job on them."""
        bucket, folder = self._settings.bucket, _folder(run_id)
        dataset = f"{folder}judge-input.jsonl"
        try:
            self._s3.put_object(Bucket=bucket, Key=dataset, Body=lines.encode())
            started = self._bedrock.create_evaluation_job(
                jobName=run_id.lower(),
                roleArn=self._settings.judge_role_arn,
                applicationType="RagEvaluation",
                evaluationConfig={
                    "automated": {
                        "datasetMetricConfigs": [
                            {
                                "taskType": "QuestionAndAnswer",
                                "dataset": {
                                    "name": SOURCE,
                                    "datasetLocation": {
                                        "s3Uri": f"s3://{bucket}/{dataset}"
                                    },
                                },
                                "metricNames": list(METRICS),
                            }
                        ],
                        "evaluatorModelConfig": {
                            "bedrockEvaluatorModels": [{"modelIdentifier": JUDGE_MODEL}]
                        },
                    }
                },
                inferenceConfig={
                    "ragConfigs": [
                        {
                            "precomputedRagSourceConfig": {
                                "retrieveSourceConfig": {"ragSourceIdentifier": SOURCE}
                            }
                        }
                    ]
                },
                outputDataConfig={"s3Uri": f"s3://{bucket}/{folder}judged/"},
            )
        except (BotoCoreError, ClientError) as error:
            message = f"the judge couldn't be started: {reason(error)}"
            raise SiteError(message) from error
        return JudgeJob(
            id=started["jobArn"].rpartition("/")[2], environment=self._environment
        )

    def judged(self, run_id: str, job: JudgeJob) -> str | None:
        """Every output file of a completed job, one after the other."""
        try:
            status = self._bedrock.get_evaluation_job(jobIdentifier=self._arn(job))[
                "status"
            ]
            if status in _GOING:
                return None
            if status != "Completed":
                message = (
                    f"the judge's job ended as {status}; Bedrock's console says why"
                )
                raise SiteError(message)
            output = "".join(self._output_files(f"{_folder(run_id)}judged/"))
        except (BotoCoreError, ClientError) as error:
            message = f"the judge's result can't be read: {reason(error)}"
            raise SiteError(message) from error
        # CI publishes it, and an ARN names the account.
        return re.sub(r"(?<=:)\d{12}(?=:)", "000000000000", output)

    def stop_judge(self, job: JudgeJob) -> None:
        """Stop the evaluation job."""
        try:
            self._bedrock.stop_evaluation_job(jobIdentifier=self._arn(job))
        except (BotoCoreError, ClientError) as error:
            message = f"the judge couldn't be stopped: {reason(error)}"
            raise SiteError(message) from error

    def _search_environment(self) -> dict[str, str]:
        try:
            assumed = self._sts.assume_role(
                RoleArn=self._settings.search_role_arn,
                RoleSessionName="evals-policy-search",
                DurationSeconds=_SESSION_S,
            )["Credentials"]
        except (BotoCoreError, ClientError) as error:
            message = f"the search's role can't be assumed: {reason(error)}"
            raise SiteError(message) from error
        # Nothing of the caller's own access: a profile would win over the role.
        inherited = {k: v for k, v in os.environ.items() if not k.startswith("AWS_")}
        return {
            **inherited,
            **self._settings.search_environment,
            "AWS_REGION": self._region,
            "AWS_DEFAULT_REGION": self._region,
            "AWS_ACCESS_KEY_ID": assumed["AccessKeyId"],
            "AWS_SECRET_ACCESS_KEY": assumed["SecretAccessKey"],
            "AWS_SESSION_TOKEN": assumed["SessionToken"],
        }

    def _arn(self, job: JudgeJob) -> str:
        account = self._settings.judge_role_arn.split(":")[4]
        return f"arn:aws:bedrock:{self._region}:{account}:evaluation-job/{job.id}"

    def _output_files(self, prefix: str) -> Iterable[str]:
        pages = self._s3.get_paginator("list_objects_v2").paginate(
            Bucket=self._settings.bucket, Prefix=prefix
        )
        for page in pages:
            for found in page.get("Contents", []):
                key = found.get("Key", "")
                if key.endswith("_output.jsonl"):
                    file = self._s3.get_object(Bucket=self._settings.bucket, Key=key)
                    yield file["Body"].read().decode().rstrip("\n") + "\n"


def _folder(run_id: str) -> str:
    # The only prefix of the project's buckets that the CI test role may write to.
    return f"test-runs/{run_id}/"

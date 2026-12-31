"""How the suite reaches AWS: a process under another role, and an evaluation job."""

import json
import sys
from importlib.util import find_spec
from typing import Any

import boto3
import pytest
from botocore.stub import Stubber

from evals.collect import SiteError
from evals.policy_search.deployed import DeployedSearch
from evals.policy_search.recording import JudgeJob

_ACCOUNT = "123456789012"
_ROLES = f"arn:aws:iam::{_ACCOUNT}:role/aip-c01-capstone-dev-claims-handling"
_SEARCH_ROLE = f"{_ROLES}-search-policy"
_JUDGE_ROLE = f"{_ROLES}-evaluation"
_RUN = "20270104T090000Z-policy-search"
_JOB = JudgeJob(id="abc123def456", environment="dev")
_JOB_ARN = f"arn:aws:bedrock:us-east-1:{_ACCOUNT}:evaluation-job/abc123def456"

# Answers every question with the environment it runs in.
_ECHO = """
import json, os, sys
mine = {k: v for k, v in os.environ.items() if k.startswith(("AWS", "CLAIMS"))}
results = [
    {"passages": [
        {"id": s["question"], "topic": "", "clause_ids": [json.dumps(mine)], "text": ""}
    ]}
    for s in json.load(sys.stdin)["searches"]
]
print("a log line", file=sys.stderr)
json.dump({"results": results}, sys.stdout)
"""


@pytest.fixture
def environment(moto: str) -> str:
    """The parameter and the bucket that claims-handling leaves."""
    assert moto
    session = boto3.session.Session()
    session.client("s3").create_bucket(Bucket="agent")
    session.client("ssm").put_parameter(
        Name="/aip-c01-capstone/dev/claims-handling/policy-search-evals",
        Value=json.dumps(
            {
                "search_role_arn": _SEARCH_ROLE,
                "search_environment": {"CLAIMS_HANDLING_KNOWLEDGE_BASE_ID": "KB1"},
                "judge_role_arn": _JUDGE_ROLE,
                "bucket": "agent",
            }
        ),
        Type="String",
    )
    return "dev"


def _site(environment: str, *command: str) -> DeployedSearch:
    return DeployedSearch(environment, command=(sys.executable, *command))


def test_the_search_runs_with_the_roles_credentials_and_not_the_callers(
    environment: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A profile of the caller would win over them."""
    monkeypatch.setenv("AWS_CONTAINER_CREDENTIALS_FULL_URI", "http://127.0.0.1/mine")
    first, second = _site(environment, "-c", _ECHO).search(["one?", "two?"])

    assert [first.passages[0].id, second.passages[0].id] == ["one?", "two?"]
    seen = json.loads(first.passages[0].clause_ids[0])
    assert set(seen) == {
        "AWS_ACCESS_KEY_ID",
        "AWS_DEFAULT_REGION",
        "AWS_REGION",
        "AWS_SECRET_ACCESS_KEY",
        "AWS_SESSION_TOKEN",
        "CLAIMS_HANDLING_KNOWLEDGE_BASE_ID",
    }
    # STS's keys for a role start so; a user's start with AKIA.
    assert seen["AWS_ACCESS_KEY_ID"].startswith("ASIA")


@pytest.mark.parametrize(
    "script",
    ["raise SystemExit(1)", "print('no JSON')", "print('{\"results\": []}')"],
)
def test_a_command_that_gives_no_results_is_an_error(
    environment: str, script: str
) -> None:
    """Not a run in which nothing was found."""
    with pytest.raises(SiteError):
        _site(environment, "-c", script).search(["one?"])


def test_the_pipeline_has_the_command() -> None:
    """Only its name connects the two: evals can't import a deployable."""
    assert find_spec("claims_handling_pipeline.search_policy_command") is not None


def test_an_environment_without_the_parameter_is_named(moto: str) -> None:
    """Claims-handling wasn't applied since the suite came."""
    assert moto
    with pytest.raises(SiteError, match="policy-search-evals can't be read"):
        DeployedSearch("dev")


def _stubbed(
    environment: str, monkeypatch: pytest.MonkeyPatch
) -> tuple[DeployedSearch, Stubber]:
    """Bedrock's own model checks what is sent: moto has no evaluation jobs."""
    bedrock = boto3.session.Session().client("bedrock")
    site = _site(environment)
    monkeypatch.setattr(site, "_bedrock", bedrock)
    stubber = Stubber(bedrock)
    stubber.activate()
    return site, stubber


def test_the_judge_is_a_retrieve_only_job_on_our_own_passages(
    environment: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With Nova Pro, and only the two metrics such a job has."""
    site, bedrock = _stubbed(environment, monkeypatch)
    folder = f"s3://agent/test-runs/{_RUN}/"
    metrics: dict[str, Any] = {
        "taskType": "QuestionAndAnswer",
        "dataset": {
            "name": "policy-search",
            "datasetLocation": {"s3Uri": f"{folder}judge-input.jsonl"},
        },
        "metricNames": ["Builtin.ContextRelevance", "Builtin.ContextCoverage"],
    }
    bedrock.add_response(
        "create_evaluation_job",
        {"jobArn": _JOB_ARN},
        {
            "jobName": "20270104t090000z-policy-search",
            "roleArn": _JUDGE_ROLE,
            "applicationType": "RagEvaluation",
            "evaluationConfig": {
                "automated": {
                    "datasetMetricConfigs": [metrics],
                    "evaluatorModelConfig": {
                        "bedrockEvaluatorModels": [
                            {"modelIdentifier": "amazon.nova-pro-v1:0"}
                        ]
                    },
                }
            },
            "inferenceConfig": {
                "ragConfigs": [
                    {
                        "precomputedRagSourceConfig": {
                            "retrieveSourceConfig": {
                                "ragSourceIdentifier": "policy-search"
                            }
                        }
                    }
                ]
            },
            "outputDataConfig": {"s3Uri": f"{folder}judged/"},
        },
    )

    # The ARN stays out of the recording, which CI publishes.
    assert site.start_judge(_RUN, "one line\n") == _JOB

    stored = boto3.session.Session().client("s3")
    dataset = stored.get_object(
        Bucket="agent", Key=f"test-runs/{_RUN}/judge-input.jsonl"
    )
    assert dataset["Body"].read() == b"one line\n"


def _status(status: str) -> dict[str, object]:
    return {
        "jobName": "job",
        "status": status,
        "jobArn": _JOB_ARN,
        "roleArn": _JUDGE_ROLE,
        "jobType": "Automated",
        "evaluationConfig": {
            "automated": {
                "datasetMetricConfigs": [
                    {
                        "taskType": "QuestionAndAnswer",
                        "dataset": {"name": "policy-search"},
                        "metricNames": ["Builtin.ContextRelevance"],
                    }
                ]
            }
        },
        "inferenceConfig": {
            "ragConfigs": [
                {
                    "precomputedRagSourceConfig": {
                        "retrieveSourceConfig": {"ragSourceIdentifier": "x"}
                    }
                }
            ]
        },
        "outputDataConfig": {"s3Uri": "s3://agent/x"},
        "creationTime": 0,
    }


def test_the_judges_output_is_read_once_the_job_is_done(
    environment: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Whatever folders Bedrock makes, and without the account's number."""
    site, bedrock = _stubbed(environment, monkeypatch)
    asked = {"jobIdentifier": _JOB_ARN}
    bedrock.add_response("get_evaluation_job", _status("InProgress"), asked)
    bedrock.add_response("get_evaluation_job", _status("Completed"), asked)
    bedrock.add_response("get_evaluation_job", _status("Failed"), asked)
    s3 = boto3.session.Session().client("s3")
    prefix = f"test-runs/{_RUN}/judged/job/id"
    s3.put_object(Bucket="agent", Key=f"{prefix}/a_output.jsonl", Body=_JOB_ARN)
    s3.put_object(Bucket="agent", Key=f"{prefix}/manifest.json", Body=b"{}")

    assert site.judged(_RUN, _JOB) is None
    assert site.judged(_RUN, _JOB) == _JOB_ARN.replace(_ACCOUNT, "0" * 12) + "\n"
    with pytest.raises(SiteError, match="ended as Failed"):
        site.judged(_RUN, _JOB)


def test_a_refusal_names_only_its_kind(
    environment: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """AWS's message has the account in it."""
    site, bedrock = _stubbed(environment, monkeypatch)
    bedrock.add_client_error("stop_evaluation_job", "AccessDeniedException", _JOB_ARN)

    with pytest.raises(SiteError, match=r"AccessDeniedException$") as refused:
        site.stop_judge(_JOB)
    assert _ACCOUNT not in str(refused.value)

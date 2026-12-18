# GitHub Actions reaches AWS through OIDC only; no long-lived keys (#26, #32).
# One role per job kind, each trusted on one GitHub environment:
#   plan        <env>-plan   read-only: tofu plan on PRs
#   apply       <env>-apply  tofu apply; the GitHub environment allows main only
#   test_runner <env>-test   cloud tests and evals: invoke + test data, no deploy

locals {
  github_oidc_host = "token.actions.githubusercontent.com"

  ci_roles = {
    plan        = { name = "${var.project}-${var.environment}-ci-plan", github_environment = "${var.environment}-plan" }
    apply       = { name = "${var.project}-${var.environment}-ci-apply", github_environment = "${var.environment}-apply" }
    test_runner = { name = "${var.project}-${var.environment}-ci-test-runner", github_environment = "${var.environment}-test" }
  }

  # repo:<owner>@<owner id>/<repo>@<repo id>: the immutable ID-based sub prefix.
  github_sub_prefix = "repo:${var.github.owner}@${var.github.owner_id}/${var.github.repo}@${var.github.repo_id}"
}

resource "aws_iam_openid_connect_provider" "github" {
  url            = "https://${local.github_oidc_host}"
  client_id_list = ["sts.amazonaws.com"]
}

data "aws_iam_policy_document" "ci_trust" {
  for_each = local.ci_roles

  statement {
    sid     = "GitHubEnvironment"
    effect  = "Allow"
    actions = ["sts:AssumeRoleWithWebIdentity"]

    principals {
      type        = "Federated"
      identifiers = [aws_iam_openid_connect_provider.github.arn]
    }

    condition {
      test     = "StringEquals"
      variable = "${local.github_oidc_host}:aud"
      values   = ["sts.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "${local.github_oidc_host}:sub"
      values   = ["${local.github_sub_prefix}:environment:${each.value.github_environment}"]
    }
  }
}

resource "aws_iam_role" "ci" {
  for_each = local.ci_roles

  name                 = each.value.name
  description          = "GitHub Actions ${each.key} role (OIDC, environment ${each.value.github_environment})"
  assume_role_policy   = data.aws_iam_policy_document.ci_trust[each.key].json
  max_session_duration = 3600
}

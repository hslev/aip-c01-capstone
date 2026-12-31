# Offline: the models the account subscribes to through AWS Marketplace, planned against
# a mocked AWS provider. The reranker comes from ADR 0003 of Claims Handling (#172).

mock_provider "aws" {
  # aws_iam_policy validates its JSON at plan; a mocked random string fails that.
  # Assertions read the documents' statements, not this JSON.
  mock_data "aws_iam_policy_document" {
    defaults = { json = "{}" }
  }
  mock_data "aws_bedrock_foundation_model_agreement_offers" {
    defaults = { offers = [{ offer_id = "offer-mock", offer_token = "mock", term_details = [] }] }
  }
  # Attributes the provider validates as ARNs need ARN-shaped mock values.
  mock_resource "aws_sns_topic" {
    defaults = { arn = "arn:aws:sns:us-east-1:123456789012:mock" }
  }
  mock_resource "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::123456789012:role/mock" }
  }
  mock_resource "aws_iam_policy" {
    defaults = { arn = "arn:aws:iam::123456789012:policy/mock" }
  }
}

# Inputs: tests/terraform.tfvars (shared by every test file).

run "the_account_is_subscribed_to_the_reranker_at_its_public_offer" {
  command = plan

  assert {
    condition = (
      aws_bedrock_foundation_model_agreement.reranker.model_id == "cohere.rerank-v3-5:0"
      && data.aws_bedrock_foundation_model_agreement_offers.reranker.offer_type == "PUBLIC"
    )
    error_message = "The Policy search reranks with Cohere Rerank 3.5, which needs a Marketplace agreement."
  }
}

# An agreement accepts a licence and a price, so only the owner makes one.
run "ci_reads_model_agreements_and_makes_none" {
  command = plan

  assert {
    condition = alltrue([
      for doc in [data.aws_iam_policy_document.ci_plan, data.aws_iam_policy_document.ci_apply] : anytrue([
        for s in doc.statement : s.actions == toset([
          "bedrock:GetFoundationModelAvailability",
          "bedrock:ListFoundationModelAgreementOffers",
        ])
      ])
    ])
    error_message = "Both deploy roles must read the agreement, or no plan of bootstrap works."
  }

  assert {
    condition = alltrue(flatten([
      for doc in concat(
        [
          data.aws_iam_policy_document.ci_plan,
          data.aws_iam_policy_document.ci_apply,
          data.aws_iam_policy_document.ci_test_runner,
        ],
        values(data.aws_iam_policy_document.ci_stack),
        ) : [
        for s in doc.statement : [
          for a in s.actions :
          !startswith(a, "aws-marketplace:")
          && !contains(["bedrock:CreateFoundationModelAgreement", "bedrock:DeleteFoundationModelAgreement"], a)
        ]
      ]
    ]))
    error_message = "No CI role may subscribe the account to a model, or end a subscription."
  }
}

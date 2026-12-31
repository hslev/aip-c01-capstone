# Models sold through AWS Marketplace need one agreement per account. Making it accepts
# the provider's licence and price, so it lives here, where the owner applies by hand:
# CI may read an agreement but not make one, and its apply fails if one is missing.

data "aws_bedrock_foundation_model_agreement_offers" "reranker" {
  model_id   = "cohere.rerank-v3-5:0"
  offer_type = "PUBLIC"
}

# The Policy search (claims-handling's knowledge_base.tf) orders its passages with it.
resource "aws_bedrock_foundation_model_agreement" "reranker" {
  model_id    = data.aws_bedrock_foundation_model_agreement_offers.reranker.model_id
  offer_token = data.aws_bedrock_foundation_model_agreement_offers.reranker.offers[0].offer_token

  lifecycle {
    # Another token for the same offer would replace the agreement.
    ignore_changes = [offer_token]
  }
}

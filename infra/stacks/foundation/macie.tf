# Macie looks for personal data in S3 and watches the buckets' access settings. It is one
# setting per account and AWS Region, so it lives here; what it looks for and which
# findings matter is claims-handling's (macie.tf there), and OpenTofu has no resource for
# which buckets it reads by itself (`mise run //infra:macie:configure`).
#
# Creating this starts Macie's 30-day free trial and then its bill (DEVS.md, "Macie").

resource "aws_macie2_account" "this" {
  status = "ENABLED"

  lifecycle {
    # Destroying it deletes every finding and setting.
    prevent_destroy = true
    # cost-guard pauses Macie at the budget cap, and only its reset may turn it back on.
    ignore_changes = [status]
  }
}

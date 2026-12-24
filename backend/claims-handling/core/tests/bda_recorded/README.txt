Recorded in us-east-1 on 2026-12-24, from real runs over evals/golden/proof-of-loss/pol-001,
a synthetic document.

job_metadata.json         What Bedrock Data Automation (BDA) wrote when the job ended.
                          BUCKET, OUTPUT_PREFIX, INPUT_KEY and JOB_ID stand for the run's
                          own names, and the tests fill them in.
result.json               The custom output. Only the blueprint's ARN was replaced.
standard_output.json      The page text that BDA writes beside the custom output, from
                          another run than the two files above. BUCKET, INPUT_KEY and
                          PAGE_ID stand for its own names.
detect_pii_entities.json  Comprehend's answer to exactly that page text, unchanged. Its
                          ADDRESS spans start two characters early, at the "*" before
                          the value.

DEVS.md, "Deploy the document pipeline", says how to record them again.

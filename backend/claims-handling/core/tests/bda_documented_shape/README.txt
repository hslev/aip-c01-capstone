Built from the response shape AWS documents, NOT recorded from the real service.

job_metadata.json  what BDA writes when a job ends; BUCKET, OUTPUT_PREFIX, INPUT_KEY
                   and JOB_ID are filled in by the test.
result.json        the custom output for evals/golden/proof-of-loss/pol-001, with
                   made-up confidences and boxes.

Replace both with a real run's files after the first deploy (DEVS.md, "Deploy the
document pipeline"), and rename the folder to bda_recorded.

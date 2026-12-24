NOT recordings. Written by hand from the AWS documentation on 2026-12-24, because
nobody had run either call for this project yet. Replace both files with real answers
after the first deploy: DEVS.md, "Deploy the document pipeline", says how.

standard_output.json      The page text Bedrock Data Automation writes beside the custom
                          output, cut down to what we read (pages[].representation).
                          Its words are those of evals/golden/proof-of-loss/pol-001, a
                          synthetic document; the layout is a guess.
detect_pii_entities.json  Comprehend's answer to exactly that text: the documented shape,
                          with made-up scores and the offsets the documentation implies.
                          What the real service finds, and misses, is not known.

https://docs.aws.amazon.com/bedrock/latest/userguide/bda-output-documents.html
https://docs.aws.amazon.com/comprehend/latest/APIReference/API_DetectPiiEntities.html

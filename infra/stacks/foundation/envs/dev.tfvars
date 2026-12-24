# The dev site's origin: the web stack's `site_url` output, known only after its
# first apply (foundation, then web, then this value and foundation again; see
# DEVS.md). It changes only if the CloudFront distribution is recreated.
web_origins = ["https://d2gp1x9rqtksjc.cloudfront.net"]

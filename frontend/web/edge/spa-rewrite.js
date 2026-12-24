// CloudFront Function (runtime 2.0) on viewer requests to the site's own
// behaviour, deployed by infra/stacks/web. App routes have no object in the
// bucket, so every path whose last segment has no file extension gets the app
// shell. Not a distribution-wide custom error response: that would also turn
// the API's 403 and 404 answers into index.html.
// oxlint-disable-next-line no-unused-vars -- CloudFront calls `handler` by name (expires 2027-12-31)
function handler(event) {
  const request = event.request;
  const lastSegment = request.uri.slice(request.uri.lastIndexOf("/") + 1);
  if (!lastSegment.includes(".")) {
    request.uri = "/index.html";
  }
  return request;
}

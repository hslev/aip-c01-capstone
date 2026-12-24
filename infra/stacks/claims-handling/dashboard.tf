# The one dashboard of Claims Handling (#105): is it healthy, what is it doing, what
# does it cost. An account's first three dashboards are free up to 50 metrics each, and a
# breakdown is a query over the logs, which costs only when someone looks.
#
# A row is a list of widgets: { width, type, properties }. Position and size follow from
# the order, so a later slice adds a widget to its row and nothing else moves by hand.

locals {
  # BDA's custom output, per page (https://aws.amazon.com/bedrock/pricing/).
  extraction_price_per_page = 0.05

  dashboard_rows = [
    {
      title = "Health"
      widgets = [{
        width = 24
        type  = "alarm"
        properties = {
          title  = "Alarms"
          alarms = [for alarm in aws_cloudwatch_metric_alarm.this : alarm.arn]
        }
      }]
    },
    {
      title = "Pipeline"
      widgets = [
        {
          width = 8
          type  = "metric"
          properties = {
            title = "Runs"
            stat  = "Sum"
            metrics = concat(
              [for name in ["ExecutionsStarted", "ExecutionsSucceeded", "ExecutionsFailed", "ExecutionsTimedOut"] :
              ["AWS/States", name, "StateMachineArn", aws_sfn_state_machine.proof_of_loss.arn]],
              [
                [local.metric_namespace, "StaleRuns", "service", local.pipeline_service],
                # The API writes it: it ends those runs.
                [local.metric_namespace, "SupersededRuns", "service", "claims-handling-api"],
              ],
            )
          }
        },
        {
          width = 8
          type  = "metric"
          properties = {
            title = "Time Bedrock Data Automation takes (s)"
            metrics = [for stat in ["p50", "Maximum"] :
              [local.metric_namespace, "ExtractionSeconds", "service", local.pipeline_service, { stat = stat, label = stat }]
            ]
          }
        },
        {
          width = 8
          type  = "log"
          properties = {
            title = "Failed steps by kind"
            view  = "table"
            query = join(" | ", concat(
              [for step in module.step : "SOURCE '/aws/lambda/${step.function_name}'"],
              [
                "filter message = 'step failed'",
                "stats count(*) as failures by operation, error_category, error_leaf",
                "sort failures desc",
              ],
            ))
          }
        },
      ]
    },
    {
      title = "Review and redaction"
      widgets = [
        {
          width = 8
          type  = "metric"
          properties = {
            title = "Time in Awaiting Review (s)"
            metrics = [for stat in ["p50", "p90"] :
              [local.metric_namespace, "ReviewWaitSeconds", "service", "claims-handling-api", { stat = stat, label = stat }]
            ]
          }
        },
        {
          width = 8
          type  = "metric"
          properties = {
            title = "Documents that couldn't be read, and lost review signals"
            stat  = "Sum"
            metrics = [
              [local.metric_namespace, "ExtractionsFailed", "service", local.pipeline_service],
              [local.metric_namespace, "ReviewSignalsFailed", "service", "claims-handling-api"],
            ]
          }
        },
        {
          width = 8
          type  = "metric"
          properties = {
            # No alarm: the Claim's Review goes on, and its page has a note.
            title   = "Documents without a redacted copy"
            stat    = "Sum"
            metrics = [[local.metric_namespace, "RedactionsFailed", "service", local.pipeline_service]]
          }
        },
      ]
    },
    {
      title = "Cost"
      widgets = [{
        width = 24
        type  = "metric"
        properties = {
          title = "Extraction: pages read and what they cost ($)"
          view  = "singleValue"
          stat  = "Sum"
          # One number for the whole time range the reader chose.
          setPeriodToTimeRange = true
          metrics = [
            [local.metric_namespace, "PagesExtracted", "service", local.pipeline_service, { id = "pages", label = "Pages" }],
            [{ expression = "pages * ${local.extraction_price_per_page}", id = "cost", label = "Cost ($)" }],
          ]
        }
      }]
    },
    {
      title = "API and WebSocket"
      widgets = [
        {
          width = 5
          type  = "metric"
          properties = {
            title = "Requests and errors"
            stat  = "Sum"
            metrics = concat(
              [for name in ["Count", "4XXError", "5XXError"] :
              ["AWS/ApiGateway", name, "ApiName", local.api_dimensions.ApiName, "Stage", local.api_dimensions.Stage]],
              [[local.metric_namespace, "UnexpectedErrors", "service", "claims-handling-api"]],
            )
          }
        },
        {
          width = 4
          type  = "metric"
          properties = {
            title = "Latency (ms)"
            metrics = [for stat in ["p50", "p95"] :
              ["AWS/ApiGateway", "Latency", "ApiName", local.api_dimensions.ApiName, "Stage", local.api_dimensions.Stage, { stat = stat, label = stat }]
            ]
          }
        },
        {
          width = 5
          type  = "log"
          properties = {
            title = "Answers by route"
            view  = "table"
            query = join(" | ", [
              "SOURCE '${aws_cloudwatch_log_group.api_access.name}'",
              "stats count(*) as answers, pct(duration_ms, 95) as p95_ms by method, route, status",
              "sort answers desc",
            ])
          }
        },
        {
          width = 5
          type  = "metric"
          properties = {
            title = "Pages connected, and messages they missed"
            stat  = "Sum"
            metrics = [
              ["AWS/ApiGateway", "ConnectCount", "ApiId", aws_apigatewayv2_api.live.id, "Stage", aws_apigatewayv2_stage.live.name],
              [local.metric_namespace, "NotifierSendsFailed", "service", "claims-handling-live"],
            ]
          }
        },
        {
          width = 5
          type  = "log"
          properties = {
            title = "Stale connections removed"
            query = join(" | ", [
              "SOURCE '/aws/lambda/${module.live["notifier"].function_name}'",
              "filter message = 'stale connection removed'",
              "stats count(*) as stale by bin(1h)",
            ])
          }
        },
      ]
    },
  ]

  pipeline_service = "claims-handling-pipeline"
  # A heading of 1, then widgets of 6, in a grid 24 wide.
  dashboard_row_height = 7

  dashboard_widgets = flatten([
    for y, row in local.dashboard_rows : concat(
      [{
        type       = "text"
        x          = 0
        y          = y * local.dashboard_row_height
        width      = 24
        height     = 1
        properties = jsonencode({ markdown = "## ${row.title}" })
      }],
      [for i, widget in row.widgets : {
        type   = widget.type
        x      = sum(concat([0], [for before in slice(row.widgets, 0, i) : before.width]))
        y      = y * local.dashboard_row_height + 1
        width  = widget.width
        height = local.dashboard_row_height - 1
        # As text: widgets of different shapes can't share a list otherwise.
        properties = jsonencode(merge(widget.type == "text" || widget.type == "alarm" ? {} : { region = var.region }, widget.properties))
      }],
    )
  ])
}

resource "aws_cloudwatch_dashboard" "this" {
  dashboard_name = local.name_prefix
  dashboard_body = jsonencode({
    widgets = [for widget in local.dashboard_widgets : merge(widget, { properties = jsondecode(widget.properties) })]
  })
}

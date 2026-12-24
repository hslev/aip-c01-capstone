# When an operator gets an email (#105): something needs a person, and the description
# starts with what to do first. The steps are in DEVS.md, "When an alarm arrives".
# A document that can't be read is no alarm: the Adjuster sees that and can act.
#
# A new alarm is one more entry here; the tests then hold it to the same rules. Each
# metric in it costs $0.10 a month beyond the account's ten free ones.

locals {
  alarms = {
    pipeline-run-failed = {
      description = "Fix the cause, then redrive the run: it carries on from the step that failed. A Proof of Loss run failed or timed out, and its Claim doesn't reach Awaiting Review by itself. A document that couldn't be read is not such a run."
      expression  = "FILL(failed, 0) + FILL(timed_out, 0)"
      metrics = {
        for id, name in { failed = "ExecutionsFailed", timed_out = "ExecutionsTimedOut" } : id => {
          namespace              = "AWS/States"
          name                   = name
          stat                   = "Sum"
          dimensions             = { StateMachineArn = aws_sfn_state_machine.proof_of_loss.arn }
        }
      }
    }
    upload-event-undelivered = {
      description = "Fix why delivery failed, then send the event again: start a run by hand with what the message holds. The queue holds only events that were never delivered, so no run knows of these uploads."
      metrics = {
        waiting = {
          namespace  = "AWS/SQS"
          name       = "ApproximateNumberOfMessagesVisible"
          stat       = "Maximum"
          dimensions = { QueueName = aws_sqs_queue.undelivered_uploads.name }
        }
      }
    }
    live-update-undelivered = {
      description = "Check the notifier's logs for 'notifier failed', then empty the queue: open pages missed a message, and each asks the API again by itself, so nothing is lost and nothing has to be sent again."
      metrics = {
        waiting = {
          namespace  = "AWS/SQS"
          name       = "ApproximateNumberOfMessagesVisible"
          stat       = "Maximum"
          dimensions = { QueueName = aws_sqs_queue.undelivered_live_updates.name }
        }
      }
    }
    review-signal-failed = {
      description = "Stop the orphaned run: the Review or the new document stands and nothing is lost, but the run that waited was never told and waits on. The API's log line 'review signal failed' names the Claim."
      metrics = {
        signals = {
          namespace = local.metric_namespace
          name      = "ReviewSignalsFailed"
          stat      = "Sum"
          # The API writes it, not the pipeline.
          dimensions = { service = "claims-handling-api" }
        }
      }
    }
    unexpected-api-error = {
      description = "Search the API's logs for error_category about:blank: this is a bug, and the line names the exception and the trace."
      metrics = {
        unexpected = {
          namespace  = local.metric_namespace
          name       = "UnexpectedErrors"
          stat       = "Sum"
          dimensions = { service = "claims-handling-api" }
        }
      }
    }
    api-failing = {
      description = "Check Aurora, then the API function: the API gave at least 5 server errors in each of two 5-minute periods in a row."
      threshold   = 5
      periods     = 2
      metrics = {
        server_errors = {
          namespace  = "AWS/ApiGateway"
          name       = "5XXError"
          stat       = "Sum"
          dimensions = local.api_dimensions
        }
      }
    }
  }

  # As in the code: claims_handling.adapters.metrics.
  metric_namespace = "ClaimsHandling"
  api_dimensions = {
    ApiName = aws_api_gateway_rest_api.claims.name
    Stage   = aws_api_gateway_stage.claims.stage_name
  }
}

resource "aws_cloudwatch_metric_alarm" "this" {
  for_each = local.alarms

  alarm_name          = "${local.name_prefix}-${each.key}"
  alarm_description   = each.value.description
  comparison_operator = "GreaterThanOrEqualToThreshold"
  threshold           = try(each.value.threshold, 1)
  evaluation_periods  = try(each.value.periods, 1)

  # Nothing ran, so nothing failed.
  treat_missing_data = "notBreaching"

  # Never the budget-alarm topic: any message there fires the kill switch.
  alarm_actions = [module.foundation.ops_alarm_topic_arn]

  dynamic "metric_query" {
    for_each = each.value.metrics

    content {
      id          = metric_query.key
      return_data = !can(each.value.expression)

      metric {
        namespace   = metric_query.value.namespace
        metric_name = metric_query.value.name
        dimensions  = metric_query.value.dimensions
        stat        = metric_query.value.stat
        period      = 300
      }
    }
  }

  dynamic "metric_query" {
    for_each = can(each.value.expression) ? [each.value.expression] : []

    content {
      id          = "total"
      expression  = metric_query.value
      label       = each.key
      return_data = true
    }
  }
}

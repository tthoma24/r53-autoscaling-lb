data "archive_file" "lambda_zip" {
  type        = "zip"
  source_file = "${path.module}/lambda_function/update_asg_dns.py"
  output_path = "${path.module}/lambda_function/update_asg_dns.zip"
}

resource "aws_iam_role" "lambda_exec_role" {
  name = "Lambda_update_asg_ip_to_dns"

  assume_role_policy = jsonencode({
    Version = "2012-10-17",
    Statement = [{
      Effect    = "Allow",
      Principal = { Service = "lambda.amazonaws.com" },
      Action    = "sts:AssumeRole",
    }],
  })
}

resource "aws_iam_policy" "lambda_policy" {
  name        = "Lambda_update_asg_dns_policy"
  description = "Permissions for Lambda to modify Route 53 and access EC2"
  policy      = jsonencode({
    Version = "2012-10-17",
    Statement: [
      {
        Action: [
          "route53:List*",
          "route53:ChangeResourceRecordSets",
        ],
        Effect   = "Allow",
        Resource = "arn:aws:route53:::hostedzone/$(var.hosted_zone_id)",
      },
      {
        Action   = ["ec2:DescribeInstances"],
        Effect   = "Allow",
        Resource = "*",
      },
      {
        Effect   = "Allow",
        Action   = [
          "logs:CreateLogGroup",
          "logs:CreateLogStream",
          "logs:PutLogEvents",
        ],
        Resource = "arn:aws:logs:*:*:*",
      },
    ],
  })
}

resource "aws_iam_role_policy_attachment" "lambda_policy_attachment" {
  role       = aws_iam_role.lambda_exec_role.name
  policy_arn = aws_iam_policy.lambda_policy.arn
}

resource "aws_lambda_function" "update_asg_dns" {
  function_name = "update-asg-dns"
  description   = "Updates Route 53 DNS records with ASG instance IPs"
  role          = aws_iam_role.lambda_exec_role.arn
  handler       = "update_asg_dns.lambda_handler"
  runtime       = "python3.14"
  filename      = data.archive_file.lambda_zip.output_path
  timeout       = 600

  environment {
    variables = {
      HOSTED_ZONE_ID  = var.hosted_zone_id
      ASG_TO_DNS = jsonencode(var.asg_name_to_dns)
    }
  }
}

resource "aws_cloudwatch_event_rule" "ec2_state_change_rule" {
  name        = "ec2-state-change-rule"
  description = "Triggers Lambda on EC2 instance state changes"
  event_pattern = jsonencode({
    "source": ["aws.ec2"],
    "detail-type": ["EC2 Instance State-change Notification"],
    "detail": {
      "state": ["running", "shutting-down"],
    },
  })
}

resource "aws_cloudwatch_event_rule" "autoscaling_lifecycle_transition_rule" {
  name        = "autoscaling-lifecycle-transition-rule"
  description = "Triggers Lambda on AutoScaling Group Lifecycle Transition changes"
  event_pattern = jsonencode({
    "source": ["aws.autoscaking"],
    "detail-type": ["EC2 Instance-launch Lifecycle Action"],
    "detail": {
      "LifecycleTransition": ["autoscaling:EC2_INSTANCE_LAUNCHING", "autoscaling:EC2_INSTANCE_TERMINATING"],
    },
  })
}

resource "aws_cloudwatch_event_target" "ec2_lambda_target" {
  rule      = aws_cloudwatch_event_rule.autoscaling_lifecycle_transition_rule.name
  target_id = "ec2_lambda_target"
  arn       = aws_lambda_function.update_asg_dns.arn
}

resource "aws_cloudwatch_event_target" "autoscaling_lambda_target" {
  rule      = aws_cloudwatch_event_rule.autoscaling_lifchange_rule.name
  target_id = "autoscaling_lambda_target"
  arn       = aws_lambda_function.update_asg_dns.arn
}

resource "aws_lambda_permission" "allow_eventbridge_ec2" {
  statement_id  = "AllowExecutionFromEventBridge"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.update_asg_dns.function_name
  principal     = "events.amazonaws.com"
  source_arn    = aws_cloudwatch_event_rule.ec2_state_change_rule.arn
}

resource "aws_lambda_permission" "allow_eventbridge_autoscaling" {
  statement_id  = "AllowExecutionFromEventBridge"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.update_asg_dns.function_name
  principal     = "events.amazonaws.com"
  source_arn    = aws_cloudwatch_event_rule.autoscaling_lifecycle_transition_rule.arn
}


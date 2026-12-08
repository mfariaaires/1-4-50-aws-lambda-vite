# The ZIP only contains first-party code: boto3 is already provided by the Python 3.12
# runtime and pymongo is never imported when STORAGE_BACKEND=dynamodb.
data "archive_file" "lambda_zip" {
  type        = "zip"
  source_dir  = "${path.module}/../lambda"
  output_path = "${path.module}/build/lambda.zip"

  excludes = [
    "**/__pycache__",
    "**/__pycache__/**",
    "**/*.pyc",
    "**/*.pyo",
    "**/.pytest_cache/**",
    "**/.ruff_cache/**",
    "**/.DS_Store",
    "**/*.log",
    "**/*.tmp",
    "**/*~",
  ]
}

resource "aws_cloudwatch_log_group" "lambda" {
  name              = "/aws/lambda/${var.project_name}-api"
  retention_in_days = var.log_retention_days
}

resource "aws_lambda_function" "api" {
  function_name = "${var.project_name}-api"
  description   = "Todo List REST API (API Gateway v2 -> DynamoDB)"
  role          = aws_iam_role.lambda_exec.arn

  runtime       = "python3.12"
  handler       = "handler.lambda_handler"
  architectures = ["arm64"]
  memory_size   = var.lambda_memory_size
  timeout       = var.lambda_timeout

  filename         = data.archive_file.lambda_zip.output_path
  source_code_hash = data.archive_file.lambda_zip.output_base64sha256

  environment {
    variables = {
      STORAGE_BACKEND   = "dynamodb"
      TABLE_NAME        = aws_dynamodb_table.todo_tasks.name
      CORS_ALLOW_ORIGIN = var.cors_allow_origin
      LOG_LEVEL         = "INFO"
    }
  }

  depends_on = [
    aws_cloudwatch_log_group.lambda,
    aws_iam_role_policy_attachment.lambda_basic_execution,
    aws_iam_role_policy.lambda_dynamodb,
  ]
}

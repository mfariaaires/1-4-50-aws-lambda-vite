resource "aws_dynamodb_table" "todo_tasks" {
  name         = var.table_name
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "id"

  attribute {
    name = "id"
    type = "S"
  }

  # Encryption at rest is always on with the AWS owned key (default, no extra cost).
}

"""Create the `todo-tasks` table in DynamoDB Local if it does not exist (idempotent).

Usage (from the repository root):
    python scripts/init_dynamodb.py

Reads TABLE_NAME, AWS_REGION and DYNAMODB_ENDPOINT_URL (defaults to http://localhost:8001).
Refuses to run without an endpoint URL so it can never touch real AWS by accident:
in AWS the table is managed by Terraform.
"""

import os
import sys
import time

import boto3
from botocore.exceptions import ClientError, EndpointConnectionError

MAX_ATTEMPTS = 30
RETRY_DELAY_SECONDS = 1.0


def main() -> int:
    table_name = os.getenv("TABLE_NAME", "todo-tasks")
    region = os.getenv("AWS_REGION", "us-east-1")
    endpoint = os.getenv("DYNAMODB_ENDPOINT_URL", "http://localhost:8001").strip()
    if not endpoint:
        print("DYNAMODB_ENDPOINT_URL está vacío: en AWS la tabla la gestiona Terraform.")
        return 1

    client = boto3.client(
        "dynamodb",
        region_name=region,
        endpoint_url=endpoint,
        aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID", "local"),
        aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY", "local"),
    )

    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            existing = client.list_tables()["TableNames"]
            break
        except EndpointConnectionError:
            print(f"Esperando a DynamoDB Local en {endpoint} ({attempt}/{MAX_ATTEMPTS})...")
            time.sleep(RETRY_DELAY_SECONDS)
    else:
        print(f"No se pudo conectar con DynamoDB Local en {endpoint}.")
        return 1

    if table_name in existing:
        print(f"La tabla '{table_name}' ya existe. Nada que hacer.")
        return 0

    try:
        client.create_table(
            TableName=table_name,
            AttributeDefinitions=[{"AttributeName": "id", "AttributeType": "S"}],
            KeySchema=[{"AttributeName": "id", "KeyType": "HASH"}],
            BillingMode="PAY_PER_REQUEST",
        )
    except ClientError as exc:
        if exc.response["Error"]["Code"] != "ResourceInUseException":
            raise
    client.get_waiter("table_exists").wait(TableName=table_name)
    print(f"Tabla '{table_name}' creada (PK: id String, PAY_PER_REQUEST).")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""DynamoDB adapter (AWS DynamoDB or DynamoDB Local) built on boto3.

Uses only the actions granted by the Lambda IAM policy:
PutItem, GetItem, UpdateItem, DeleteItem and Scan.
"""

import logging
from typing import Any

from botocore.exceptions import BotoCoreError, ClientError

from domain.exceptions import StorageError
from domain.models import Task
from domain.repository import TaskRepository

logger = logging.getLogger(__name__)


class DynamoDBTaskRepository(TaskRepository):
    def __init__(self, table: Any) -> None:
        """`table` is a boto3 `dynamodb.Table` resource (injected for testability)."""
        self._table = table

    @classmethod
    def from_settings(
        cls,
        table_name: str,
        *,
        region_name: str,
        endpoint_url: str | None = None,
    ) -> "DynamoDBTaskRepository":
        import boto3  # lazy: keeps the MongoDB/Vercel path free of boto3 import cost

        options: dict[str, Any] = {"region_name": region_name}
        if endpoint_url:
            # DynamoDB Local: credentials come from env (any dummy value is accepted).
            options["endpoint_url"] = endpoint_url
        resource = boto3.resource("dynamodb", **options)
        return cls(resource.Table(table_name))

    def add(self, task: Task) -> None:
        try:
            self._table.put_item(
                Item=task.to_dict(),
                ConditionExpression="attribute_not_exists(id)",
            )
        except (ClientError, BotoCoreError) as exc:
            raise _storage_error("put_item", exc) from exc

    def get(self, task_id: str) -> Task | None:
        try:
            response = self._table.get_item(Key={"id": task_id})
        except (ClientError, BotoCoreError) as exc:
            raise _storage_error("get_item", exc) from exc
        item = response.get("Item")
        return Task.from_dict(item) if item else None

    def list_all(self) -> list[Task]:
        items: list[dict[str, Any]] = []
        scan_kwargs: dict[str, Any] = {}
        try:
            while True:  # Scan returns at most 1 MB per page
                response = self._table.scan(**scan_kwargs)
                items.extend(response.get("Items", []))
                last_key = response.get("LastEvaluatedKey")
                if not last_key:
                    break
                scan_kwargs["ExclusiveStartKey"] = last_key
        except (ClientError, BotoCoreError) as exc:
            raise _storage_error("scan", exc) from exc
        return [Task.from_dict(item) for item in items]

    def update(
        self,
        task_id: str,
        *,
        updated_at: str,
        title: str | None = None,
        completed: bool | None = None,
    ) -> Task | None:
        names = {"#updatedAt": "updatedAt"}
        values: dict[str, Any] = {":updatedAt": updated_at}
        assignments = ["#updatedAt = :updatedAt"]
        if title is not None:
            names["#title"] = "title"
            values[":title"] = title
            assignments.append("#title = :title")
        if completed is not None:
            names["#completed"] = "completed"
            values[":completed"] = completed
            assignments.append("#completed = :completed")

        try:
            response = self._table.update_item(
                Key={"id": task_id},
                UpdateExpression="SET " + ", ".join(assignments),
                # Prevents UpdateItem from silently creating ("upserting") a new item.
                ConditionExpression="attribute_exists(id)",
                ExpressionAttributeNames=names,
                ExpressionAttributeValues=values,
                ReturnValues="ALL_NEW",
            )
        except ClientError as exc:
            if _error_code(exc) == "ConditionalCheckFailedException":
                return None
            raise _storage_error("update_item", exc) from exc
        except BotoCoreError as exc:
            raise _storage_error("update_item", exc) from exc
        return Task.from_dict(response["Attributes"])

    def delete(self, task_id: str) -> bool:
        try:
            response = self._table.delete_item(Key={"id": task_id}, ReturnValues="ALL_OLD")
        except (ClientError, BotoCoreError) as exc:
            raise _storage_error("delete_item", exc) from exc
        return "Attributes" in response


def _error_code(exc: ClientError) -> str:
    return str(exc.response.get("Error", {}).get("Code", ""))


def _storage_error(operation: str, exc: Exception) -> StorageError:
    logger.error("DynamoDB %s failed: %s", operation, exc.__class__.__name__)
    return StorageError(f"DynamoDB {operation} failed")

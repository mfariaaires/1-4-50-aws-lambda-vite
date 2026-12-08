"""MongoDB Atlas adapter built on pymongo (used by the Vercel deployment).

Documents store the task UUID as `_id` so lookups use the default primary index.
"""

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from domain.exceptions import StorageError
from domain.models import Task
from domain.repository import TaskRepository

logger = logging.getLogger(__name__)


class MongoDBTaskRepository(TaskRepository):
    def __init__(self, collection: Any) -> None:
        """`collection` is a pymongo (or mongomock) Collection, injected for testability."""
        self._collection = collection

    @classmethod
    def from_settings(
        cls, uri: str, *, db_name: str, collection_name: str
    ) -> "MongoDBTaskRepository":
        from pymongo import MongoClient  # lazy: never imported by the AWS Lambda path

        # The client is created once per warm instance and reused between invocations.
        client: Any = MongoClient(uri, serverSelectionTimeoutMS=5000, appname="todo-serverless")
        return cls(client[db_name][collection_name])

    def add(self, task: Task) -> None:
        with _translate_errors("insert_one"):
            self._collection.insert_one(_to_document(task))

    def get(self, task_id: str) -> Task | None:
        with _translate_errors("find_one"):
            document = self._collection.find_one({"_id": task_id})
        return _from_document(document) if document else None

    def list_all(self) -> list[Task]:
        with _translate_errors("find"):
            documents = list(self._collection.find({}))
        return [_from_document(doc) for doc in documents]

    def update(
        self,
        task_id: str,
        *,
        updated_at: str,
        title: str | None = None,
        completed: bool | None = None,
    ) -> Task | None:
        from pymongo import ReturnDocument

        changes: dict[str, Any] = {"updatedAt": updated_at}
        if title is not None:
            changes["title"] = title
        if completed is not None:
            changes["completed"] = completed
        with _translate_errors("find_one_and_update"):
            document = self._collection.find_one_and_update(
                {"_id": task_id},
                {"$set": changes},
                upsert=False,
                return_document=ReturnDocument.AFTER,
            )
        return _from_document(document) if document else None

    def delete(self, task_id: str) -> bool:
        with _translate_errors("delete_one"):
            result = self._collection.delete_one({"_id": task_id})
        return result.deleted_count == 1


def _to_document(task: Task) -> dict[str, Any]:
    data = task.to_dict()
    data["_id"] = data.pop("id")
    return data


def _from_document(document: dict[str, Any]) -> Task:
    data = dict(document)
    data["id"] = data.pop("_id")
    return Task.from_dict(data)


@contextmanager
def _translate_errors(operation: str) -> Iterator[None]:
    """Convert any pymongo error into StorageError without leaking connection details."""
    from pymongo.errors import PyMongoError

    try:
        yield
    except PyMongoError as exc:
        logger.error("MongoDB %s failed: %s", operation, exc.__class__.__name__)
        raise StorageError(f"MongoDB {operation} failed") from exc

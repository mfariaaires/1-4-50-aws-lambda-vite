"""MongoDBTaskRepository against mongomock (no real MongoDB Atlas)."""

from unittest.mock import MagicMock

import mongomock
import pytest
from pymongo.errors import ServerSelectionTimeoutError

from domain.exceptions import StorageError
from domain.models import Task
from infrastructure.mongodb_repository import MongoDBTaskRepository

TASK_ID = "550e8400-e29b-41d4-a716-446655440000"
TASK = Task(TASK_ID, "Tarea", False, "2026-12-08T17:00:00.000Z", "2026-12-08T17:00:00.000Z")


@pytest.fixture
def collection():
    return mongomock.MongoClient()["todo"]["tasks"]


@pytest.fixture
def repository(collection):
    return MongoDBTaskRepository(collection)


def test_stores_uuid_as_primary_key(repository, collection):
    repository.add(TASK)
    assert collection.find_one({"_id": TASK_ID})["title"] == "Tarea"
    assert repository.get(TASK_ID) == TASK


def test_get_missing(repository):
    assert repository.get(TASK_ID) is None


def test_list_all(repository):
    repository.add(TASK)
    assert repository.list_all() == [TASK]


def test_update_and_no_upsert(repository):
    assert repository.update(TASK_ID, updated_at="t2", completed=True) is None
    assert repository.list_all() == []
    repository.add(TASK)
    updated = repository.update(TASK_ID, updated_at="t2", completed=True, title="Nuevo")
    assert (updated.title, updated.completed, updated.updated_at) == ("Nuevo", True, "t2")
    assert updated.created_at == TASK.created_at


def test_delete(repository):
    repository.add(TASK)
    assert repository.delete(TASK_ID) is True
    assert repository.delete(TASK_ID) is False


def test_driver_errors_become_storage_error():
    collection = MagicMock()
    collection.find.side_effect = ServerSelectionTimeoutError("driver detail LEAK-CANARY-7F3A")
    with pytest.raises(StorageError) as exc:
        MongoDBTaskRepository(collection).list_all()
    assert "LEAK-CANARY" not in str(exc.value)

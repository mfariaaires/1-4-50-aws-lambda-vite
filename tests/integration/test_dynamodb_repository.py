"""DynamoDBTaskRepository against a moto-emulated table (no real AWS)."""

from unittest.mock import MagicMock

import pytest
from botocore.exceptions import ClientError

from domain.exceptions import StorageError
from domain.models import Task
from infrastructure.dynamodb_repository import DynamoDBTaskRepository

TASK_ID = "550e8400-e29b-41d4-a716-446655440000"


def make_task(task_id: str = TASK_ID, title: str = "Tarea", created: str = "00") -> Task:
    timestamp = f"2026-12-08T17:00:{created}.000Z"
    return Task(task_id, title, False, timestamp, timestamp)


@pytest.fixture
def repository(dynamodb_table):
    return DynamoDBTaskRepository(dynamodb_table)


def test_add_and_get(repository):
    task = make_task()
    repository.add(task)
    assert repository.get(TASK_ID) == task


def test_get_missing_returns_none(repository):
    assert repository.get(TASK_ID) is None


def test_add_never_overwrites_existing_id(repository):
    repository.add(make_task())
    with pytest.raises(StorageError):
        repository.add(make_task(title="Otra"))


def test_list_all_follows_scan_pagination(repository, dynamodb_table):
    for index in range(30):
        repository.add(make_task(f"00000000-0000-4000-8000-{index:012d}", "x" * 190))
    # Force multiple pages by limiting the page size through the low-level table.
    original_scan = dynamodb_table.scan
    calls = []

    def paged_scan(**kwargs):
        calls.append(kwargs)
        return original_scan(Limit=7, **kwargs)

    repository._table = MagicMock(scan=paged_scan)
    assert len(repository.list_all()) == 30
    assert len(calls) > 1


def test_update_partial_fields(repository):
    repository.add(make_task())
    updated = repository.update(TASK_ID, updated_at="2026-12-08T18:00:00.000Z", completed=True)
    assert updated == Task(
        TASK_ID, "Tarea", True, "2026-12-08T17:00:00.000Z", "2026-12-08T18:00:00.000Z"
    )
    renamed = repository.update(TASK_ID, updated_at="2026-12-08T19:00:00.000Z", title="Nuevo")
    assert renamed.title == "Nuevo"
    assert renamed.completed is True


def test_update_missing_returns_none_and_does_not_upsert(repository):
    assert repository.update(TASK_ID, updated_at="2026-12-08T18:00:00.000Z", title="X") is None
    assert repository.get(TASK_ID) is None


def test_delete(repository):
    repository.add(make_task())
    assert repository.delete(TASK_ID) is True
    assert repository.delete(TASK_ID) is False


@pytest.mark.parametrize("method", ["get_item", "scan", "update_item", "delete_item", "put_item"])
def test_driver_errors_become_storage_error(method):
    error = ClientError({"Error": {"Code": "ProvisionedThroughputExceededException"}}, method)
    table = MagicMock(**{f"{method}.side_effect": error})
    repository = DynamoDBTaskRepository(table)
    calls = {
        "get_item": lambda: repository.get(TASK_ID),
        "scan": repository.list_all,
        "update_item": lambda: repository.update(TASK_ID, updated_at="t", title="x"),
        "delete_item": lambda: repository.delete(TASK_ID),
        "put_item": lambda: repository.add(make_task()),
    }
    with pytest.raises(StorageError):
        calls[method]()


def test_from_settings_supports_custom_endpoint():
    repository = DynamoDBTaskRepository.from_settings(
        "todo-tasks", region_name="us-east-1", endpoint_url="http://localhost:8001"
    )
    assert repository._table.meta.client.meta.endpoint_url == "http://localhost:8001"

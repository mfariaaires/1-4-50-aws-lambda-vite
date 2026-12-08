"""Shared fixtures. `lambda/` is put on sys.path by pyproject.toml (pytest `pythonpath`)."""

import itertools
import uuid
from collections.abc import Callable, Iterator

import boto3
import pytest
from moto import mock_aws

from domain.models import Task
from domain.repository import TaskRepository

TABLE_NAME = "todo-tasks"


class InMemoryTaskRepository(TaskRepository):
    """Test double implementing the repository port with a dict."""

    def __init__(self) -> None:
        self.items: dict[str, Task] = {}

    def add(self, task: Task) -> None:
        self.items[task.id] = task

    def get(self, task_id: str) -> Task | None:
        return self.items.get(task_id)

    def list_all(self) -> list[Task]:
        return list(self.items.values())

    def update(self, task_id, *, updated_at, title=None, completed=None):
        current = self.items.get(task_id)
        if current is None:
            return None
        updated = Task(
            id=current.id,
            title=current.title if title is None else title,
            completed=current.completed if completed is None else completed,
            created_at=current.created_at,
            updated_at=updated_at,
        )
        self.items[task_id] = updated
        return updated

    def delete(self, task_id: str) -> bool:
        return self.items.pop(task_id, None) is not None


def make_clock() -> Callable[[], str]:
    """Deterministic, strictly increasing ISO timestamps (one second apart)."""
    counter = itertools.count()
    return lambda: f"2026-12-08T17:00:{next(counter):02d}.000Z"


def make_id_factory() -> Callable[[], str]:
    counter = itertools.count(1)
    return lambda: str(uuid.UUID(int=next(counter)))


@pytest.fixture(autouse=True)
def aws_test_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fake credentials so no test can ever reach real AWS."""
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_SESSION_TOKEN", "testing")
    monkeypatch.setenv("AWS_REGION", "us-east-1")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    monkeypatch.delenv("DYNAMODB_ENDPOINT_URL", raising=False)


@pytest.fixture
def memory_repository() -> InMemoryTaskRepository:
    return InMemoryTaskRepository()


@pytest.fixture
def dynamodb_table() -> Iterator[object]:
    """A moto-emulated `todo-tasks` table with the same schema as Terraform."""
    with mock_aws():
        resource = boto3.resource("dynamodb", region_name="us-east-1")
        table = resource.create_table(
            TableName=TABLE_NAME,
            AttributeDefinitions=[{"AttributeName": "id", "AttributeType": "S"}],
            KeySchema=[{"AttributeName": "id", "KeyType": "HASH"}],
            BillingMode="PAY_PER_REQUEST",
        )
        table.wait_until_exists()
        yield table

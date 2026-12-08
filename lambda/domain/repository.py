"""Repository port: the only persistence contract the application layer knows about."""

from abc import ABC, abstractmethod

from domain.models import Task


class TaskRepository(ABC):
    """Storage-agnostic interface implemented by DynamoDB and MongoDB adapters.

    Implementations must translate driver errors into domain.exceptions.StorageError.
    """

    @abstractmethod
    def add(self, task: Task) -> None:
        """Persist a new task."""

    @abstractmethod
    def get(self, task_id: str) -> Task | None:
        """Return the task or None if it does not exist."""

    @abstractmethod
    def list_all(self) -> list[Task]:
        """Return every stored task (unordered)."""

    @abstractmethod
    def update(
        self,
        task_id: str,
        *,
        updated_at: str,
        title: str | None = None,
        completed: bool | None = None,
    ) -> Task | None:
        """Atomically update an existing task. Return None if it does not exist
        (implementations must never create a task on update)."""

    @abstractmethod
    def delete(self, task_id: str) -> bool:
        """Delete the task. Return False if it did not exist."""

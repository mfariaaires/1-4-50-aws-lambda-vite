"""Task use cases: CRUD, status filter and case-insensitive title search."""

from collections.abc import Callable, Mapping
from typing import Any

from domain.exceptions import NotFoundError, ValidationError
from domain.models import (
    Task,
    TaskStatus,
    new_task_id,
    parse_status,
    utc_now_iso,
    validate_completed,
    validate_task_id,
    validate_title,
)
from domain.repository import TaskRepository

UPDATABLE_FIELDS = ("title", "completed")


class TaskService:
    def __init__(
        self,
        repository: TaskRepository,
        *,
        clock: Callable[[], str] = utc_now_iso,
        id_factory: Callable[[], str] = new_task_id,
    ) -> None:
        self._repository = repository
        self._clock = clock
        self._id_factory = id_factory

    def list_tasks(self, status: str | None = None, query: str | None = None) -> list[Task]:
        """List tasks ordered by createdAt desc (ties broken by id desc).

        Filtering and search run here because DynamoDB has no case-insensitive
        'contains'; for a todo list a full Scan is cheap (see ADR 003).
        """
        status_filter = parse_status(status)
        needle = (query or "").strip().casefold()

        tasks = self._repository.list_all()
        if status_filter is TaskStatus.PENDING:
            tasks = [task for task in tasks if not task.completed]
        elif status_filter is TaskStatus.COMPLETED:
            tasks = [task for task in tasks if task.completed]
        if needle:
            tasks = [task for task in tasks if needle in task.title.casefold()]

        return sorted(tasks, key=lambda task: (task.created_at, task.id), reverse=True)

    def get_task(self, task_id: str) -> Task:
        canonical_id = validate_task_id(task_id)
        task = self._repository.get(canonical_id)
        if task is None:
            raise _not_found(canonical_id)
        return task

    def create_task(self, payload: Mapping[str, Any]) -> Task:
        """Create a task. Unknown fields (id, createdAt...) are ignored on purpose."""
        if "title" not in payload:
            raise ValidationError(
                "El título es obligatorio.", {"field": "title", "reason": "required"}
            )
        title = validate_title(payload["title"])
        completed = validate_completed(payload["completed"]) if "completed" in payload else False

        now = self._clock()
        task = Task(
            id=self._id_factory(),
            title=title,
            completed=completed,
            created_at=now,
            updated_at=now,
        )
        self._repository.add(task)
        return task

    def update_task(self, task_id: str, payload: Mapping[str, Any]) -> Task:
        """Partial update of title and/or completed (at least one required)."""
        canonical_id = validate_task_id(task_id)
        if not any(field in payload for field in UPDATABLE_FIELDS):
            raise ValidationError(
                "Debes indicar al menos uno de los campos 'title' o 'completed'.",
                {"fields": list(UPDATABLE_FIELDS), "reason": "required"},
            )
        title = validate_title(payload["title"]) if "title" in payload else None
        completed = validate_completed(payload["completed"]) if "completed" in payload else None

        task = self._repository.update(
            canonical_id, updated_at=self._clock(), title=title, completed=completed
        )
        if task is None:
            raise _not_found(canonical_id)
        return task

    def delete_task(self, task_id: str) -> str:
        canonical_id = validate_task_id(task_id)
        if not self._repository.delete(canonical_id):
            raise _not_found(canonical_id)
        return canonical_id


def _not_found(task_id: str) -> NotFoundError:
    return NotFoundError("La tarea solicitada no existe.", {"id": task_id})

"""Task entity and pure domain validation rules."""

import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from domain.exceptions import InvalidIdError, InvalidQueryError, ValidationError

TITLE_MIN_LENGTH = 1
TITLE_MAX_LENGTH = 200


class TaskStatus(StrEnum):
    """Filter values accepted by GET /tasks?status=..."""

    ALL = "all"
    PENDING = "pending"
    COMPLETED = "completed"


@dataclass(frozen=True, slots=True)
class Task:
    """A todo item. Timestamps are ISO 8601 UTC strings with millisecond precision."""

    id: str
    title: str
    completed: bool
    created_at: str
    updated_at: str

    def to_dict(self) -> dict[str, Any]:
        """Public JSON representation (camelCase, as defined by the API contract)."""
        return {
            "id": self.id,
            "title": self.title,
            "completed": self.completed,
            "createdAt": self.created_at,
            "updatedAt": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Task":
        """Build a Task from its camelCase representation (used by storage adapters)."""
        return cls(
            id=str(data["id"]),
            title=str(data["title"]),
            completed=bool(data["completed"]),
            created_at=str(data["createdAt"]),
            updated_at=str(data["updatedAt"]),
        )


def utc_now_iso() -> str:
    """Current UTC time as ISO 8601 with milliseconds and 'Z' suffix."""
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def new_task_id() -> str:
    return str(uuid.uuid4())


def validate_title(value: Any) -> str:
    """Return the stripped title or raise ValidationError."""
    if not isinstance(value, str):
        raise ValidationError(
            "El título debe ser una cadena de texto.",
            {"field": "title", "reason": "type"},
        )
    title = value.strip()
    if len(title) < TITLE_MIN_LENGTH:
        raise ValidationError(
            "El título es obligatorio y no puede estar vacío.",
            {"field": "title", "reason": "empty"},
        )
    if len(title) > TITLE_MAX_LENGTH:
        raise ValidationError(
            f"El título no puede superar los {TITLE_MAX_LENGTH} caracteres.",
            {"field": "title", "reason": "too_long", "maxLength": TITLE_MAX_LENGTH},
        )
    return title


def validate_completed(value: Any) -> bool:
    """Strict boolean check: 0/1, "true" or null are rejected."""
    if not isinstance(value, bool):
        raise ValidationError(
            "El campo 'completed' debe ser booleano (true o false).",
            {"field": "completed", "reason": "type"},
        )
    return value


def validate_task_id(value: Any) -> str:
    """Return the canonical lowercase UUID string or raise InvalidIdError."""
    try:
        return str(uuid.UUID(str(value)))
    except (ValueError, TypeError, AttributeError):
        raise InvalidIdError(
            "El identificador de la tarea no es un UUID válido.",
            {"id": str(value)},
        ) from None


def parse_status(value: str | None) -> TaskStatus:
    """Parse the optional status filter (missing or empty means 'all')."""
    if value is None or value.strip() == "":
        return TaskStatus.ALL
    try:
        return TaskStatus(value.strip().lower())
    except ValueError:
        raise InvalidQueryError(
            "El parámetro 'status' debe ser 'all', 'pending' o 'completed'.",
            {"param": "status", "allowed": [status.value for status in TaskStatus]},
        ) from None

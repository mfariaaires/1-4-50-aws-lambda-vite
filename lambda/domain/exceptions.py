"""Typed domain errors. HTTP status mapping lives in interfaces/http_router.py."""

from typing import Any


class DomainError(Exception):
    """Base class for errors that are safe to expose to API clients."""

    code = "DOMAIN_ERROR"

    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details: dict[str, Any] = details or {}


class ValidationError(DomainError):
    """Payload fields do not satisfy the business rules (HTTP 422)."""

    code = "VALIDATION_ERROR"


class InvalidIdError(DomainError):
    """Path identifier is not a valid UUID (HTTP 400)."""

    code = "INVALID_ID"


class InvalidQueryError(DomainError):
    """Query string parameter has an unsupported value (HTTP 400)."""

    code = "INVALID_QUERY"


class NotFoundError(DomainError):
    """Requested task does not exist (HTTP 404)."""

    code = "NOT_FOUND"


class StorageError(Exception):
    """Unexpected persistence failure. Its message is never sent to clients (HTTP 500)."""

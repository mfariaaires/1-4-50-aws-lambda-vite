"""Repository selection driven by environment variables (STORAGE_BACKEND)."""

import os
from collections.abc import Mapping
from dataclasses import dataclass

from domain.repository import TaskRepository

DYNAMODB = "dynamodb"
MONGODB = "mongodb"
SUPPORTED_BACKENDS = (DYNAMODB, MONGODB)


class ConfigurationError(RuntimeError):
    """Invalid or incomplete runtime configuration (reported as HTTP 500)."""


@dataclass(frozen=True, slots=True)
class StorageSettings:
    backend: str = DYNAMODB
    table_name: str = "todo-tasks"
    aws_region: str = "us-east-1"
    dynamodb_endpoint_url: str | None = None
    mongodb_uri: str | None = None
    mongodb_db_name: str = "todo"
    mongodb_collection: str = "tasks"

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "StorageSettings":
        env = os.environ if env is None else env

        def value(name: str, default: str | None = None) -> str | None:
            raw = env.get(name, "").strip()
            return raw or default

        return cls(
            backend=(value("STORAGE_BACKEND", DYNAMODB) or DYNAMODB).lower(),
            table_name=value("TABLE_NAME", "todo-tasks") or "todo-tasks",
            aws_region=value("AWS_REGION") or value("AWS_DEFAULT_REGION") or "us-east-1",
            dynamodb_endpoint_url=value("DYNAMODB_ENDPOINT_URL"),
            mongodb_uri=value("MONGODB_URI"),
            mongodb_db_name=value("MONGODB_DB_NAME", "todo") or "todo",
            mongodb_collection=value("MONGODB_COLLECTION", "tasks") or "tasks",
        )


def create_repository(settings: StorageSettings) -> TaskRepository:
    """Instantiate the adapter for the configured backend (drivers imported lazily)."""
    if settings.backend == DYNAMODB:
        from infrastructure.dynamodb_repository import DynamoDBTaskRepository

        return DynamoDBTaskRepository.from_settings(
            settings.table_name,
            region_name=settings.aws_region,
            endpoint_url=settings.dynamodb_endpoint_url,
        )
    if settings.backend == MONGODB:
        if not settings.mongodb_uri:
            raise ConfigurationError("MONGODB_URI is required when STORAGE_BACKEND=mongodb")
        from infrastructure.mongodb_repository import MongoDBTaskRepository

        return MongoDBTaskRepository.from_settings(
            settings.mongodb_uri,
            db_name=settings.mongodb_db_name,
            collection_name=settings.mongodb_collection,
        )
    raise ConfigurationError(
        f"Unsupported STORAGE_BACKEND '{settings.backend}'. Use one of {SUPPORTED_BACKENDS}."
    )

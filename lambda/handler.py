"""AWS Lambda entrypoint (handler: handler.lambda_handler) and composition root.

The router and the repository are created once per warm container and reused.
Vercel's api/index.py reuses `get_router()` so both deployments share all the logic.
"""

import logging
import os
from functools import cache
from typing import Any

from application.task_service import TaskService
from infrastructure.factory import StorageSettings, create_repository
from interfaces.http_router import (
    Router,
    build_router,
    request_from_apigw_v2,
    response_to_apigw_v2,
)

logging.getLogger().setLevel(os.getenv("LOG_LEVEL", "INFO"))


@cache
def get_service() -> TaskService:
    return TaskService(create_repository(StorageSettings.from_env()))


@cache
def get_router() -> Router:
    return build_router(
        get_service,
        storage_backend=StorageSettings.from_env().backend,
        cors_allow_origin=os.getenv("CORS_ALLOW_ORIGIN", "*").strip() or "*",
    )


def reset_runtime() -> None:
    """Drop cached instances (used by tests after changing environment variables)."""
    get_service.cache_clear()
    get_router.cache_clear()


def lambda_handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    request = request_from_apigw_v2(event)
    response = get_router().dispatch(request)
    return response_to_apigw_v2(response)

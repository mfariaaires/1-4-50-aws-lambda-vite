"""Dependency-free HTTP mini-framework shared by AWS Lambda, the local server and Vercel.

- `Router` matches method + path templates (`/tasks/{id}`), answers CORS preflights,
  returns 404/405 and maps domain errors to a fixed JSON error envelope.
- `request_from_apigw_v2` / `response_to_apigw_v2` translate API Gateway v2
  (HTTP API, payload format 2.0) events.
"""

import base64
import json
import logging
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from application.task_service import TaskService
from domain.exceptions import (
    DomainError,
    InvalidIdError,
    InvalidQueryError,
    NotFoundError,
    ValidationError,
)

logger = logging.getLogger(__name__)

API_VERSION = "1.0.0"
ALLOWED_METHODS = ("GET", "POST", "PUT", "DELETE", "OPTIONS")
ALLOWED_HEADERS = ("Content-Type", "Authorization")

DOMAIN_ERROR_STATUS: dict[type[DomainError], int] = {
    ValidationError: 422,
    InvalidIdError: 400,
    InvalidQueryError: 400,
    NotFoundError: 404,
}


@dataclass(slots=True)
class HttpRequest:
    method: str
    path: str
    query: dict[str, str] = field(default_factory=dict)
    headers: dict[str, str] = field(default_factory=dict)
    # Raw bytes when the transport delivers them undecoded (base64 events, Vercel):
    # they are decoded strictly in parse_json_object, never with character replacement.
    body: str | bytes | None = None


@dataclass(slots=True)
class HttpResponse:
    status_code: int
    body: Any = None
    headers: dict[str, str] = field(default_factory=dict)


class HttpError(Exception):
    """Transport-level error (malformed JSON, unknown route, unsupported method)."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        details: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details or {}
        self.headers = headers or {}


RouteHandler = Callable[[HttpRequest, dict[str, str]], HttpResponse]


@dataclass(frozen=True, slots=True)
class _Route:
    method: str
    pattern: re.Pattern[str]
    handler: RouteHandler


def _compile_path(template: str) -> re.Pattern[str]:
    regex = re.sub(r"\{(\w+)\}", r"(?P<\1>[^/]+)", template)
    return re.compile(f"^{regex}$")


def _normalize_path(path: str) -> str:
    path = "/" + path.strip().lstrip("/")
    return path.rstrip("/") or "/"


def error_body(code: str, message: str, details: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"error": {"code": code, "message": message, "details": details or {}}}


class Router:
    def __init__(self, *, cors_allow_origin: str = "*") -> None:
        self._routes: list[_Route] = []
        self._cors_allow_origin = cors_allow_origin or "*"

    def add(self, method: str, template: str, handler: RouteHandler) -> None:
        self._routes.append(_Route(method.upper(), _compile_path(template), handler))

    def dispatch(self, request: HttpRequest) -> HttpResponse:
        """Resolve the request into a response. Never raises."""
        try:
            response = self._dispatch(request)
        except HttpError as exc:
            response = HttpResponse(
                exc.status_code, error_body(exc.code, exc.message, exc.details), exc.headers
            )
        except DomainError as exc:
            status = DOMAIN_ERROR_STATUS.get(type(exc), 400)
            response = HttpResponse(status, error_body(exc.code, exc.message, exc.details))
        except Exception:
            # Storage failures, misconfiguration or bugs: log for CloudWatch, hide internals.
            logger.exception("Unhandled error processing %s %s", request.method, request.path)
            response = HttpResponse(
                500,
                error_body("INTERNAL_ERROR", "Se produjo un error interno. Inténtalo más tarde."),
            )
        response.headers = {**self._default_headers(), **response.headers}
        return response

    def _dispatch(self, request: HttpRequest) -> HttpResponse:
        method = request.method.upper()
        path = _normalize_path(request.path)

        matches = [(route, route.pattern.match(path)) for route in self._routes]
        matches = [(route, m) for route, m in matches if m]
        if method == "OPTIONS":
            return HttpResponse(204)  # CORS preflight for any path
        if not matches:
            raise HttpError(404, "ROUTE_NOT_FOUND", "La ruta solicitada no existe.", {"path": path})
        for route, match in matches:
            if route.method == method:
                return route.handler(request, match.groupdict())

        allowed = sorted({route.method for route, _ in matches} | {"OPTIONS"})
        raise HttpError(
            405,
            "METHOD_NOT_ALLOWED",
            f"El método {method} no está permitido en esta ruta.",
            {"method": method, "allowed": allowed},
            headers={"Allow": ", ".join(allowed)},
        )

    def _default_headers(self) -> dict[str, str]:
        headers = {
            "Content-Type": "application/json; charset=utf-8",
            "Access-Control-Allow-Origin": self._cors_allow_origin,
            "Access-Control-Allow-Methods": ", ".join(ALLOWED_METHODS),
            "Access-Control-Allow-Headers": ", ".join(ALLOWED_HEADERS),
            "Access-Control-Max-Age": "600",
        }
        if self._cors_allow_origin != "*":
            headers["Vary"] = "Origin"
        return headers


def parse_json_object(body: str | bytes | None) -> dict[str, Any]:
    """Parse a request body that must be a UTF-8 encoded JSON object.

    Invalid UTF-8 is rejected instead of being replaced with U+FFFD, so corrupted
    text can never be persisted silently.
    """
    if isinstance(body, bytes):
        try:
            body = body.decode("utf-8")
        except UnicodeDecodeError:
            raise HttpError(
                400, "INVALID_JSON", "El cuerpo de la petición no está codificado en UTF-8 válido."
            ) from None
    if body is None or body.strip() == "":
        raise HttpError(400, "INVALID_JSON", "El cuerpo de la petición es obligatorio.")
    try:
        payload = json.loads(body)
    except json.JSONDecodeError:
        raise HttpError(
            400, "INVALID_JSON", "El cuerpo de la petición no es JSON válido."
        ) from None
    if not isinstance(payload, dict):
        raise HttpError(400, "INVALID_JSON", "El cuerpo de la petición debe ser un objeto JSON.")
    return payload


def build_router(
    service_provider: Callable[[], TaskService],
    *,
    storage_backend: str,
    cors_allow_origin: str = "*",
) -> Router:
    """Wire the Task API routes. `service_provider` is lazy so /health never touches storage."""
    router = Router(cors_allow_origin=cors_allow_origin)

    def health(_request: HttpRequest, _params: dict[str, str]) -> HttpResponse:
        return HttpResponse(
            200, {"status": "ok", "storageBackend": storage_backend, "version": API_VERSION}
        )

    def list_tasks(request: HttpRequest, _params: dict[str, str]) -> HttpResponse:
        tasks = service_provider().list_tasks(
            status=request.query.get("status"), query=request.query.get("q")
        )
        return HttpResponse(200, [task.to_dict() for task in tasks])

    def create_task(request: HttpRequest, _params: dict[str, str]) -> HttpResponse:
        task = service_provider().create_task(parse_json_object(request.body))
        return HttpResponse(201, task.to_dict())

    def get_task(_request: HttpRequest, params: dict[str, str]) -> HttpResponse:
        return HttpResponse(200, service_provider().get_task(params["id"]).to_dict())

    def update_task(request: HttpRequest, params: dict[str, str]) -> HttpResponse:
        payload = parse_json_object(request.body)
        return HttpResponse(200, service_provider().update_task(params["id"], payload).to_dict())

    def delete_task(_request: HttpRequest, params: dict[str, str]) -> HttpResponse:
        deleted_id = service_provider().delete_task(params["id"])
        return HttpResponse(200, {"deleted": True, "id": deleted_id})

    router.add("GET", "/health", health)
    router.add("GET", "/tasks", list_tasks)
    router.add("POST", "/tasks", create_task)
    router.add("GET", "/tasks/{id}", get_task)
    router.add("PUT", "/tasks/{id}", update_task)
    router.add("DELETE", "/tasks/{id}", delete_task)
    return router


# --- API Gateway v2 (HTTP API, payload format 2.0) adapters ----------------------------


def request_from_apigw_v2(event: Mapping[str, Any]) -> HttpRequest:
    http = event.get("requestContext", {}).get("http", {})
    body = event.get("body")
    if body is not None and event.get("isBase64Encoded"):
        body = base64.b64decode(body)  # bytes: decoded strictly by parse_json_object
    raw_headers = event.get("headers") or {}
    headers = {str(name).lower(): str(value) for name, value in raw_headers.items()}
    return HttpRequest(
        method=str(http.get("method", "GET")).upper(),
        path=str(event.get("rawPath") or http.get("path") or "/"),
        query=dict(event.get("queryStringParameters") or {}),
        headers=headers,
        body=body,
    )


def response_to_apigw_v2(response: HttpResponse) -> dict[str, Any]:
    return {
        "statusCode": response.status_code,
        "headers": response.headers,
        "body": serialize_body(response),
        "isBase64Encoded": False,
    }


def serialize_body(response: HttpResponse) -> str:
    if response.status_code == 204 or response.body is None:
        return ""
    return json.dumps(response.body, ensure_ascii=False)

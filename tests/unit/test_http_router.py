import base64
import json

import pytest

from application.task_service import TaskService
from interfaces.http_router import (
    HttpRequest,
    HttpResponse,
    build_router,
    request_from_apigw_v2,
    response_to_apigw_v2,
)
from tests.conftest import make_clock, make_id_factory

MISSING_ID = "00000000-0000-4000-8000-000000000999"
UTF8_ERROR = "El cuerpo de la petición no está codificado en UTF-8 válido."


@pytest.fixture
def service(memory_repository):
    return TaskService(memory_repository, clock=make_clock(), id_factory=make_id_factory())


@pytest.fixture
def router(service):
    return build_router(lambda: service, storage_backend="memory")


def call(router, method, path, body=None, query=None):
    raw = body if isinstance(body, (str, bytes)) or body is None else json.dumps(body)
    return router.dispatch(HttpRequest(method=method, path=path, query=query or {}, body=raw))


class TestRoutes:
    def test_health(self, router):
        response = call(router, "GET", "/health")
        assert response.status_code == 200
        assert response.body == {"status": "ok", "storageBackend": "memory", "version": "1.0.0"}

    def test_health_does_not_build_service(self):
        def explode():
            raise AssertionError("service must not be created for /health")

        router = build_router(explode, storage_backend="dynamodb")
        assert call(router, "GET", "/health").status_code == 200

    def test_crud_flow(self, router):
        created = call(router, "POST", "/tasks", {"title": "Nueva"})
        assert created.status_code == 201
        task_id = created.body["id"]

        assert call(router, "GET", f"/tasks/{task_id}").body["title"] == "Nueva"

        updated = call(router, "PUT", f"/tasks/{task_id}", {"completed": True})
        assert updated.status_code == 200
        assert updated.body["completed"] is True

        listing = call(router, "GET", "/tasks", query={"status": "completed"})
        assert [t["id"] for t in listing.body] == [task_id]

        deleted = call(router, "DELETE", f"/tasks/{task_id}")
        assert deleted.status_code == 200
        assert deleted.body == {"deleted": True, "id": task_id}
        assert call(router, "GET", "/tasks").body == []

    def test_trailing_slash_is_tolerated(self, router):
        assert call(router, "GET", "/tasks/").status_code == 200


class TestErrors:
    @pytest.mark.parametrize(
        ("body", "message_fragment"),
        [
            (None, "obligatorio"),
            ("{bad json", "JSON válido"),
            ("[1, 2]", "objeto JSON"),
            ('"text"', "objeto JSON"),
        ],
    )
    def test_invalid_json_is_400(self, router, body, message_fragment):
        response = call(router, "POST", "/tasks", body)
        assert response.status_code == 400
        assert response.body["error"]["code"] == "INVALID_JSON"
        assert message_fragment in response.body["error"]["message"]

    def test_validation_error_is_422_with_envelope(self, router):
        response = call(router, "POST", "/tasks", {"title": "   "})
        assert response.status_code == 422
        assert response.body == {
            "error": {
                "code": "VALIDATION_ERROR",
                "message": "El título es obligatorio y no puede estar vacío.",
                "details": {"field": "title", "reason": "empty"},
            }
        }

    def test_invalid_id_is_400(self, router):
        response = call(router, "GET", "/tasks/123")
        assert response.status_code == 400
        assert response.body["error"]["code"] == "INVALID_ID"

    def test_invalid_status_is_400(self, router):
        response = call(router, "GET", "/tasks", query={"status": "x"})
        assert response.status_code == 400
        assert response.body["error"]["code"] == "INVALID_QUERY"

    def test_not_found_is_404(self, router):
        response = call(router, "DELETE", f"/tasks/{MISSING_ID}")
        assert response.status_code == 404
        assert response.body["error"]["code"] == "NOT_FOUND"

    def test_unknown_route_is_404(self, router):
        response = call(router, "GET", "/nope")
        assert response.status_code == 404
        assert response.body["error"]["code"] == "ROUTE_NOT_FOUND"

    def test_unsupported_method_is_405_with_allow_header(self, router):
        response = call(router, "PATCH", "/tasks")
        assert response.status_code == 405
        assert response.body["error"]["code"] == "METHOD_NOT_ALLOWED"
        assert response.headers["Allow"] == "GET, OPTIONS, POST"

    def test_unexpected_exception_is_controlled_500(self, caplog):
        def broken_service():
            raise RuntimeError("internal detail LEAK-CANARY-7F3A")

        router = build_router(broken_service, storage_backend="mongodb")
        response = call(router, "GET", "/tasks")
        assert response.status_code == 500
        assert response.body["error"]["code"] == "INTERNAL_ERROR"
        assert "LEAK-CANARY" not in json.dumps(response.body)


class TestUtf8Bodies:
    """Raw bodies are decoded strictly: invalid UTF-8 is rejected, never replaced."""

    LATIN1_BODY = '{"title": "Preparar la presentación"}'.encode("latin-1")

    @pytest.mark.parametrize("method", ["POST", "PUT"])
    def test_invalid_utf8_is_rejected_and_nothing_is_saved(self, router, memory_repository, method):
        created = call(router, "POST", "/tasks", {"title": "Original"}).body
        path = "/tasks" if method == "POST" else f"/tasks/{created['id']}"

        response = call(router, method, path, self.LATIN1_BODY)

        assert response.status_code == 400
        assert response.body == {
            "error": {"code": "INVALID_JSON", "message": UTF8_ERROR, "details": {}}
        }
        assert [task.title for task in memory_repository.items.values()] == ["Original"]
        assert all("�" not in task.title for task in memory_repository.items.values())

    def test_valid_utf8_bytes_keep_every_character(self, router):
        title = "Preparar la presentación — ñ, ü, 漢字 y 🚀"
        response = call(router, "POST", "/tasks", json.dumps({"title": title}).encode("utf-8"))
        assert response.status_code == 201
        assert response.body["title"] == title

    def test_empty_bytes_body_is_reported_as_missing(self, router):
        response = call(router, "POST", "/tasks", b"   ")
        assert response.status_code == 400
        assert response.body["error"]["message"] == "El cuerpo de la petición es obligatorio."


class TestCors:
    def test_preflight_any_path_is_204(self, router):
        response = call(router, "OPTIONS", "/tasks/whatever")
        assert response.status_code == 204
        assert response.body is None
        assert response.headers["Access-Control-Allow-Origin"] == "*"

    def test_cors_headers_on_errors(self, router):
        response = call(router, "GET", "/nope")
        assert response.headers["Access-Control-Allow-Origin"] == "*"
        assert "DELETE" in response.headers["Access-Control-Allow-Methods"]
        assert "Content-Type" in response.headers["Access-Control-Allow-Headers"]
        assert response.headers["Content-Type"].startswith("application/json")

    def test_configurable_origin_adds_vary(self, service):
        router = build_router(
            lambda: service, storage_backend="x", cors_allow_origin="https://app.example"
        )
        headers = call(router, "GET", "/health").headers
        assert headers["Access-Control-Allow-Origin"] == "https://app.example"
        assert headers["Vary"] == "Origin"


class TestApiGatewayV2Adapters:
    def test_request_from_event(self):
        event = {
            "rawPath": "/tasks",
            "requestContext": {"http": {"method": "post", "path": "/tasks"}},
            "headers": {"Content-Type": "application/json"},
            "queryStringParameters": {"q": "pan"},
            "body": base64.b64encode(b'{"title": "a"}').decode(),
            "isBase64Encoded": True,
        }
        request = request_from_apigw_v2(event)
        assert request.method == "POST"
        assert request.path == "/tasks"
        assert request.query == {"q": "pan"}
        assert request.headers == {"content-type": "application/json"}
        assert request.body == b'{"title": "a"}'  # raw bytes, decoded strictly by the router

    def test_request_defaults(self):
        request = request_from_apigw_v2({})
        assert (request.method, request.path, request.query, request.body) == ("GET", "/", {}, None)

    def test_response_serialization_keeps_unicode(self):
        result = response_to_apigw_v2(HttpResponse(200, {"title": "Café"}, {"X": "1"}))
        assert result == {
            "statusCode": 200,
            "headers": {"X": "1"},
            "body": '{"title": "Café"}',
            "isBase64Encoded": False,
        }

    def test_no_content_has_empty_body(self):
        assert response_to_apigw_v2(HttpResponse(204))["body"] == ""

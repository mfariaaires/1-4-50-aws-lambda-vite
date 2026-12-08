"""Vercel adapter (api/index.py) with STORAGE_BACKEND=mongodb backed by mongomock."""

import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import mongomock
import pytest
from api import index as vercel

import handler

ORIGIN = "https://todo.vercel.app"
MISSING_ID = "00000000-0000-4000-8000-000000000999"
UTF8_ERROR = "El cuerpo de la petición no está codificado en UTF-8 válido."


@pytest.fixture
def mongo_client(monkeypatch):
    """Route the real factory path (create_repository -> MongoClient) to mongomock."""
    client = mongomock.MongoClient()
    monkeypatch.setenv("STORAGE_BACKEND", "mongodb")
    monkeypatch.setenv("MONGODB_URI", "mongodb://atlas.invalid/")
    monkeypatch.setenv("MONGODB_DB_NAME", "todo")
    monkeypatch.setenv("CORS_ALLOW_ORIGIN", ORIGIN)
    monkeypatch.setattr("pymongo.MongoClient", lambda *args, **kwargs: client)
    handler.reset_runtime()
    yield client
    handler.reset_runtime()


def call(method, target, body=None):
    raw = b"" if body is None else (body if isinstance(body, bytes) else json.dumps(body).encode())
    return vercel.dispatch(method, target, {"Content-Type": "application/json"}, raw)


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("/api/tasks", "/tasks"),
        ("/api/tasks/abc", "/tasks/abc"),
        ("/api/health", "/health"),
        ("/api", "/"),
        ("/api/", "/"),
        ("/tasks", "/tasks"),
        ("/apix/tasks", "/apix/tasks"),
    ],
)
def test_strip_api_prefix(path, expected):
    assert vercel.strip_api_prefix(path) == expected


def test_build_request_parses_query_and_headers():
    request = vercel.build_request(
        "get", "/api/tasks?status=pending&q=pan&q=leche&empty=", {"X-Test": "1"}, b""
    )
    assert request.method == "GET"
    assert request.path == "/tasks"
    assert request.query == {"status": "pending", "q": "pan,leche", "empty": ""}
    assert request.headers == {"x-test": "1"}
    assert request.body is None


def test_crud_with_api_prefix_persists_in_mongodb(mongo_client):
    created = call("POST", "/api/tasks", {"title": "Desplegar en Vercel"})
    assert created.status_code == 201
    task_id = created.body["id"]
    stored = mongo_client["todo"]["tasks"].find_one({"_id": task_id})
    assert stored["title"] == "Desplegar en Vercel"

    assert call("GET", f"/api/tasks/{task_id}").body == created.body
    updated = call("PUT", f"/api/tasks/{task_id}", {"completed": True})
    assert updated.body["completed"] is True

    deleted = call("DELETE", f"/api/tasks/{task_id}")
    assert deleted.body == {"deleted": True, "id": task_id}
    assert mongo_client["todo"]["tasks"].count_documents({}) == 0


def test_query_params_filter_and_search(mongo_client):
    call("POST", "/api/tasks", {"title": "Comprar pan"})
    call("POST", "/api/tasks", {"title": "Pan integral", "completed": True})
    call("POST", "/api/tasks", {"title": "Leer ADR"})

    # The three tasks may share the same millisecond (tie broken by random UUID), so this
    # test checks filtering only; ordering is covered with a fixed clock in test_task_service.
    def titles(target: str) -> list[str]:
        return sorted(t["title"] for t in call("GET", target).body)

    assert titles("/api/tasks?q=PAN") == ["Comprar pan", "Pan integral"]
    assert titles("/api/tasks?status=pending&q=pan") == ["Comprar pan"]
    assert titles("/api/tasks?status=completed") == ["Pan integral"]
    assert call("GET", "/api/tasks?status=archived").status_code == 400


def test_health_reports_mongodb(mongo_client):
    response = call("GET", "/api/health")
    assert response.status_code == 200
    assert response.body["storageBackend"] == "mongodb"


def test_cors_preflight_and_headers(mongo_client):
    preflight = call("OPTIONS", "/api/tasks/anything")
    assert preflight.status_code == 204
    assert preflight.headers["Access-Control-Allow-Origin"] == ORIGIN
    assert "DELETE" in preflight.headers["Access-Control-Allow-Methods"]
    assert call("GET", "/api/nope").headers["Access-Control-Allow-Origin"] == ORIGIN


@pytest.mark.parametrize(
    ("method", "target", "body", "status", "code"),
    [
        ("POST", "/api/tasks", b"{not json", 400, "INVALID_JSON"),
        ("POST", "/api/tasks", {"title": ""}, 422, "VALIDATION_ERROR"),
        ("PUT", f"/api/tasks/{MISSING_ID}", {"completed": "yes"}, 422, "VALIDATION_ERROR"),
        ("GET", "/api/tasks/not-a-uuid", None, 400, "INVALID_ID"),
        ("GET", f"/api/tasks/{MISSING_ID}", None, 404, "NOT_FOUND"),
        ("GET", "/api/unknown", None, 404, "ROUTE_NOT_FOUND"),
        ("PATCH", "/api/tasks", None, 405, "METHOD_NOT_ALLOWED"),
    ],
)
def test_error_envelope(mongo_client, method, target, body, status, code):
    response = call(method, target, body)
    assert response.status_code == status
    assert response.body["error"]["code"] == code


def test_invalid_utf8_body_is_rejected_and_not_persisted(mongo_client):
    latin1 = '{"title": "Configurar el despliegue en Vercel con acentuación"}'.encode("latin-1")
    response = call("POST", "/api/tasks", latin1)
    assert response.status_code == 400
    assert response.body["error"]["message"] == UTF8_ERROR
    assert mongo_client["todo"]["tasks"].count_documents({}) == 0


def test_valid_utf8_body_is_stored_verbatim(mongo_client):
    title = "Revisar la política IAM de mínimo privilegio 🔐"
    response = call("POST", "/api/tasks", json.dumps({"title": title}, ensure_ascii=False).encode())
    assert response.status_code == 201
    stored = mongo_client["todo"]["tasks"].find_one({"_id": response.body["id"]})
    assert stored["title"] == title


def test_missing_mongodb_uri_is_controlled_500(monkeypatch):
    monkeypatch.setenv("STORAGE_BACKEND", "mongodb")
    monkeypatch.delenv("MONGODB_URI", raising=False)
    handler.reset_runtime()
    try:
        response = call("GET", "/api/tasks")
        assert response.status_code == 500
        assert response.body["error"]["code"] == "INTERNAL_ERROR"
    finally:
        handler.reset_runtime()


def test_handler_class_over_real_http(mongo_client):
    """Exercise the BaseHTTPRequestHandler subclass Vercel instantiates."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), vercel.handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        request = urllib.request.Request(
            f"{base}/api/tasks",
            data=json.dumps({"title": "Desde HTTP"}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request) as response:
            assert response.status == 201
            assert response.headers["Access-Control-Allow-Origin"] == ORIGIN
            assert json.loads(response.read())["title"] == "Desde HTTP"

        with urllib.request.urlopen(f"{base}/api/tasks?q=http") as response:
            assert [t["title"] for t in json.loads(response.read())] == ["Desde HTTP"]

        options = urllib.request.Request(f"{base}/api/tasks", method="OPTIONS")
        with urllib.request.urlopen(options) as response:
            assert response.status == 204
            assert response.read() == b""

        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(f"{base}/api/tasks/bad-id")
        assert exc.value.code == 400
        assert json.loads(exc.value.read())["error"]["code"] == "INVALID_ID"

        latin1 = urllib.request.Request(
            f"{base}/api/tasks",
            data='{"title": "acción"}'.encode("latin-1"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(latin1)
        assert exc.value.code == 400
        assert "UTF-8" in json.loads(exc.value.read())["error"]["message"]
    finally:
        server.shutdown()
        server.server_close()

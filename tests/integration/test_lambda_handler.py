"""End-to-end through lambda_handler with API Gateway v2 events and a moto table."""

import base64
import json

import pytest

import handler
from infrastructure.factory import ConfigurationError, StorageSettings, create_repository

UTF8_ERROR = "El cuerpo de la petición no está codificado en UTF-8 válido."


def event(method: str, path: str, body=None, query=None) -> dict:
    return {
        "version": "2.0",
        "routeKey": "$default",
        "rawPath": path,
        "queryStringParameters": query,
        "headers": {"content-type": "application/json"},
        "requestContext": {"http": {"method": method, "path": path}},
        "body": None if body is None else json.dumps(body),
        "isBase64Encoded": False,
    }


def invoke(method, path, body=None, query=None):
    result = handler.lambda_handler(event(method, path, body, query), None)
    payload = json.loads(result["body"]) if result["body"] else None
    return result["statusCode"], payload, result["headers"]


@pytest.fixture
def lambda_env(monkeypatch, dynamodb_table):
    monkeypatch.setenv("STORAGE_BACKEND", "dynamodb")
    monkeypatch.setenv("TABLE_NAME", "todo-tasks")
    monkeypatch.setenv("CORS_ALLOW_ORIGIN", "https://todo.example")
    handler.reset_runtime()
    yield dynamodb_table
    handler.reset_runtime()


def test_full_crud_against_dynamodb(lambda_env):
    status, created, headers = invoke("POST", "/tasks", {"title": "Desplegar con Terraform"})
    assert status == 201
    assert headers["Access-Control-Allow-Origin"] == "https://todo.example"
    task_id = created["id"]
    assert lambda_env.get_item(Key={"id": task_id})["Item"]["title"] == "Desplegar con Terraform"

    status, fetched, _ = invoke("GET", f"/tasks/{task_id}")
    assert (status, fetched) == (200, created)

    status, updated, _ = invoke("PUT", f"/tasks/{task_id}", {"completed": True})
    assert status == 200
    assert updated["completed"] is True
    assert updated["updatedAt"] >= created["updatedAt"]

    status, listing, _ = invoke("GET", "/tasks", query={"status": "completed", "q": "terraform"})
    assert [t["id"] for t in listing] == [task_id]

    status, deleted, _ = invoke("DELETE", f"/tasks/{task_id}")
    assert (status, deleted) == (200, {"deleted": True, "id": task_id})
    assert invoke("GET", f"/tasks/{task_id}")[0] == 404


def test_validation_and_health(lambda_env):
    assert invoke("POST", "/tasks", {"title": "x" * 201})[0] == 422
    assert invoke("PUT", "/tasks/not-a-uuid", {"title": "x"})[0] == 400
    status, body, _ = invoke("GET", "/health")
    assert (status, body["storageBackend"]) == (200, "dynamodb")


def test_base64_body_with_invalid_utf8_is_rejected(lambda_env):
    latin1 = base64.b64encode('{"title": "Grabar la demo de la aplicación"}'.encode("latin-1"))
    raw_event = event("POST", "/tasks") | {"body": latin1.decode(), "isBase64Encoded": True}

    result = handler.lambda_handler(raw_event, None)

    assert result["statusCode"] == 400
    assert json.loads(result["body"])["error"] == {
        "code": "INVALID_JSON",
        "message": UTF8_ERROR,
        "details": {},
    }
    assert lambda_env.scan()["Items"] == []


def test_base64_body_with_valid_utf8_keeps_accents(lambda_env):
    utf8 = base64.b64encode('{"title": "Medir el arranque en frío"}'.encode())
    raw_event = event("POST", "/tasks") | {"body": utf8.decode(), "isBase64Encoded": True}

    result = handler.lambda_handler(raw_event, None)

    assert result["statusCode"] == 201
    task_id = json.loads(result["body"])["id"]
    assert lambda_env.get_item(Key={"id": task_id})["Item"]["title"] == "Medir el arranque en frío"


def test_preflight(lambda_env):
    status, body, headers = invoke("OPTIONS", "/tasks")
    assert (status, body) == (204, None)
    assert "PUT" in headers["Access-Control-Allow-Methods"]


def test_misconfiguration_returns_controlled_500(monkeypatch):
    monkeypatch.setenv("STORAGE_BACKEND", "mongodb")
    monkeypatch.delenv("MONGODB_URI", raising=False)
    handler.reset_runtime()
    try:
        status, body, _ = invoke("GET", "/tasks")
        assert status == 500
        assert body["error"]["code"] == "INTERNAL_ERROR"
        assert invoke("GET", "/health")[1]["storageBackend"] == "mongodb"
    finally:
        handler.reset_runtime()


class TestFactory:
    def test_settings_defaults(self):
        settings = StorageSettings.from_env({})
        assert settings == StorageSettings()
        assert settings.backend == "dynamodb"
        assert settings.table_name == "todo-tasks"

    def test_settings_from_env(self):
        settings = StorageSettings.from_env(
            {
                "STORAGE_BACKEND": " MongoDB ",
                "MONGODB_URI": "mongodb://localhost",
                "MONGODB_DB_NAME": "db",
                "DYNAMODB_ENDPOINT_URL": "",
            }
        )
        assert settings.backend == "mongodb"
        assert settings.mongodb_db_name == "db"
        assert settings.dynamodb_endpoint_url is None

    def test_creates_mongodb_repository_lazily(self):
        from infrastructure.mongodb_repository import MongoDBTaskRepository

        repository = create_repository(
            StorageSettings(backend="mongodb", mongodb_uri="mongodb://localhost:27017")
        )
        assert isinstance(repository, MongoDBTaskRepository)

    def test_rejects_unknown_backend(self):
        with pytest.raises(ConfigurationError):
            create_repository(StorageSettings(backend="sqlite"))

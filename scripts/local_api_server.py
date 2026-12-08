"""Local API Gateway v2 emulator: real HTTP requests -> lambda_handler(event, context).

Usage (from the repository root):
    python scripts/local_api_server.py

Listens on LOCAL_API_HOST:LOCAL_API_PORT (default 127.0.0.1:8000). Variables from a
root `.env` file are loaded if present (without overriding the real environment).
Standard library only: no web framework is needed to emulate the gateway.
"""

import base64
import json
import os
import sys
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parent.parent
LAMBDA_DIR = ROOT / "lambda"


def load_dotenv(path: Path) -> None:
    """Minimal .env loader: KEY=VALUE lines, '#' comments, no variable expansion."""
    if not path.is_file():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def build_event(method: str, target: str, headers: dict[str, str], raw_body: bytes) -> dict:
    """Translate an HTTP request into an API Gateway v2 (payload 2.0) event."""
    url = urlsplit(target)
    query = {key: ",".join(values) for key, values in parse_qs(url.query).items()}
    body: str | None = None
    is_base64 = False
    if raw_body:
        try:
            body = raw_body.decode("utf-8")
        except UnicodeDecodeError:
            body = base64.b64encode(raw_body).decode("ascii")
            is_base64 = True
    return {
        "version": "2.0",
        "routeKey": "$default",
        "rawPath": url.path,
        "rawQueryString": url.query,
        "headers": {key.lower(): value for key, value in headers.items()},
        "queryStringParameters": query or None,
        "requestContext": {
            "http": {
                "method": method,
                "path": url.path,
                "protocol": "HTTP/1.1",
                "sourceIp": "127.0.0.1",
                "userAgent": headers.get("User-Agent", ""),
            },
            "requestId": str(uuid.uuid4()),
            "stage": "$default",
            "timeEpoch": int(time.time() * 1000),
        },
        "body": body,
        "isBase64Encoded": is_base64,
    }


def make_handler_class(lambda_handler: Any) -> type[BaseHTTPRequestHandler]:
    class ApiGatewayEmulator(BaseHTTPRequestHandler):
        server_version = "LocalApiGatewayV2/1.0"

        def _handle(self) -> None:
            length = int(self.headers.get("Content-Length") or 0)
            raw_body = self.rfile.read(length) if length else b""
            event = build_event(self.command, self.path, dict(self.headers.items()), raw_body)
            context = SimpleNamespace(
                function_name="todo-api-local", aws_request_id=event["requestContext"]["requestId"]
            )
            result = lambda_handler(event, context)

            body = result.get("body") or ""
            payload = (
                base64.b64decode(body) if result.get("isBase64Encoded") else body.encode("utf-8")
            )
            self.send_response(result["statusCode"])
            for key, value in (result.get("headers") or {}).items():
                self.send_header(key, value)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            if payload and self.command != "HEAD":
                self.wfile.write(payload)

        do_GET = do_POST = do_PUT = do_DELETE = do_PATCH = do_OPTIONS = do_HEAD = _handle

    return ApiGatewayEmulator


def main() -> int:
    load_dotenv(ROOT / ".env")
    sys.path.insert(0, str(LAMBDA_DIR))  # "lambda" is a Python keyword: import its contents
    from handler import lambda_handler

    host = os.getenv("LOCAL_API_HOST", "127.0.0.1")
    port = int(os.getenv("LOCAL_API_PORT", "8000"))
    server = ThreadingHTTPServer((host, port), make_handler_class(lambda_handler))
    print(
        json.dumps(
            {
                "message": "API local escuchando",
                "url": f"http://{host}:{port}",
                "storageBackend": os.getenv("STORAGE_BACKEND", "dynamodb"),
                "dynamodbEndpoint": os.getenv("DYNAMODB_ENDPOINT_URL") or "AWS",
            },
            ensure_ascii=False,
        ),
        flush=True,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())

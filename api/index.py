"""Vercel Python serverless entrypoint (standard library only).

vercel.json rewrites /api/(.*) to this function. The `/api` prefix is stripped and the
request is delegated unchanged to the same router used by AWS Lambda
(`handler.get_router()`), so routing, validation, use cases and error handling are
shared. Only the storage adapter differs, selected with STORAGE_BACKEND=mongodb.
"""

import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

LAMBDA_DIR = Path(__file__).resolve().parent.parent / "lambda"
if str(LAMBDA_DIR) not in sys.path:
    sys.path.insert(0, str(LAMBDA_DIR))  # "lambda" is a Python keyword: import its contents

from handler import get_router  # noqa: E402
from interfaces.http_router import HttpRequest, HttpResponse, serialize_body  # noqa: E402

API_PREFIX = "/api"


def strip_api_prefix(path: str) -> str:
    """'/api/tasks/1' -> '/tasks/1', '/api' -> '/'. Paths without the prefix are kept."""
    if path == API_PREFIX or path.startswith(API_PREFIX + "/"):
        return path[len(API_PREFIX) :] or "/"
    return path


def build_request(method: str, target: str, headers: dict[str, str], body: bytes) -> HttpRequest:
    url = urlsplit(target)
    query = {
        key: ",".join(values)  # same convention as API Gateway v2 for repeated keys
        for key, values in parse_qs(url.query, keep_blank_values=True).items()
    }
    return HttpRequest(
        method=method.upper(),
        path=strip_api_prefix(url.path or "/"),
        query=query,
        headers={key.lower(): value for key, value in headers.items()},
        body=body or None,  # raw bytes: decoded strictly (UTF-8) by the shared router
    )


def dispatch(method: str, target: str, headers: dict[str, str], body: bytes) -> HttpResponse:
    return get_router().dispatch(build_request(method, target, headers, body))


class handler(BaseHTTPRequestHandler):
    """Vercel's Python runtime looks for a class named exactly `handler`."""

    def _handle(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else b""
        response = dispatch(self.command, self.path, dict(self.headers.items()), body)

        payload = serialize_body(response).encode("utf-8")
        self.send_response(response.status_code)
        for key, value in response.headers.items():
            self.send_header(key, value)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        if payload and self.command != "HEAD":
            self.wfile.write(payload)

    do_GET = do_POST = do_PUT = do_DELETE = do_PATCH = do_OPTIONS = do_HEAD = _handle

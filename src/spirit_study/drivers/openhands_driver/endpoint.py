"""A local MCP HTTP endpoint that exposes the run's corpus and blackboard."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from spirit_study.mcp.server import McpService, handle_request


def _send(
    handler: BaseHTTPRequestHandler,
    status: int,
    body: bytes,
    content_type: str = "application/json",
) -> None:
    """Write one complete HTTP response."""
    handler.send_response(status)
    handler.send_header("Content-Type", content_type)
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def _handler(service: McpService) -> type[BaseHTTPRequestHandler]:
    """Build a request handler that dispatches into one MCP service."""

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            """Answer a health probe."""
            if self.path not in {"/health", "/"}:
                self.send_error(404)
                return
            _send(self, 200, b'{"status": "ok"}')

        def do_POST(self) -> None:
            """Handle one JSON-RPC request."""
            if self.path not in {"/mcp", "/"}:
                self.send_error(404)
                return
            length = int(self.headers.get("Content-Length", "0"))
            try:
                request: Any = json.loads(self.rfile.read(length).decode("utf-8"))
            except json.JSONDecodeError:
                _send(self, 400, b'{"error": "parse error"}')
                return
            response = handle_request(service, request)
            if response is None:
                self.send_response(204)
                self.end_headers()
                return
            body = json.dumps(response, sort_keys=True).encode("utf-8")
            _send(self, 200, body)

        def log_message(self, *_args: object) -> None:
            """Silence per-request logging."""
            return

    return Handler


class McpEndpoint:
    """A threaded MCP HTTP endpoint bound to an ephemeral or fixed port.

    Entering the context manager starts the server and yields the JSON-RPC
    URL. Leaving it stops the server and joins its worker thread.
    """

    def __init__(
        self,
        service: McpService,
        host: str = "127.0.0.1",
        port: int = 0,
        public_host: str | None = None,
    ):
        self._service = service
        self._host = host
        self._port = port
        self._public_host = public_host
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    def __enter__(self) -> str:
        """Start serving in a background thread and return the URL."""
        server = ThreadingHTTPServer((self._host, self._port), _handler(self._service))
        server.daemon_threads = True
        thread = threading.Thread(
            target=server.serve_forever,
            name="openhands-mcp",
            daemon=True,
        )
        thread.start()
        self._server = server
        self._thread = thread
        return self.url

    def __exit__(self, *_exc: object) -> None:
        """Stop the server."""
        self.close()

    @property
    def url(self) -> str:
        """Return the JSON-RPC URL clients should POST to."""
        if self._server is None:
            raise RuntimeError("MCP endpoint is not running")
        host, port = self._server.server_address[:2]
        public_host = self._public_host or str(host)
        return f"http://{public_host}:{port}/mcp"

    def close(self) -> None:
        """Shut down the server and join its thread."""
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
        if self._thread is not None:
            self._thread.join(timeout=5.0)
            self._thread = None

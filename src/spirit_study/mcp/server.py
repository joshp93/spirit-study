"""A small MCP JSON-RPC server with stdio and HTTP transports."""

from __future__ import annotations

import json
import sqlite3
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from spirit_study.blackboard.store import Blackboard

SERVER_NAME = "spirit-study"
SERVER_VERSION = "0.1.0"
PROTOCOL_VERSION = "2024-11-05"

TOOLS: list[dict[str, Any]] = [
    {
        "name": "corpus_counts",
        "description": "Count focus occurrences by corpus and Strong's base.",
        "inputSchema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "search_occurrences",
        "description": "Search focus occurrences by Strong's base or book.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "strong_base": {"type": "string"},
                "book": {"type": "string"},
                "limit": {"type": "integer", "default": 20, "minimum": 1, "maximum": 200},
            },
            "required": [],
        },
    },
    {
        "name": "get_passage",
        "description": "Read one stored passage and its occurrence IDs.",
        "inputSchema": {
            "type": "object",
            "properties": {"passage_id": {"type": "string"}},
            "required": ["passage_id"],
        },
    },
    {
        "name": "get_coverage",
        "description": "Read witness coverage rows.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "witness_id": {"type": "string"},
                "book": {"type": "string"},
                "limit": {"type": "integer", "default": 50, "minimum": 1, "maximum": 500},
            },
            "required": [],
        },
    },
    {
        "name": "get_readings",
        "description": "Read the witness readings aligned to one occurrence.",
        "inputSchema": {
            "type": "object",
            "properties": {"occurrence_id": {"type": "string"}},
            "required": ["occurrence_id"],
        },
    },
    {
        "name": "blackboard_list",
        "description": "List blackboard entries by kind and status.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "kind": {
                    "type": "string",
                    "enum": ["question", "finding", "consultation", "decision"],
                },
                "status": {
                    "type": "string",
                    "enum": ["open", "investigating", "resolved", "abandoned"],
                },
            },
            "required": [],
        },
    },
    {
        "name": "blackboard_get",
        "description": "Read one blackboard entry.",
        "inputSchema": {
            "type": "object",
            "properties": {"entry_id": {"type": "string"}},
            "required": ["entry_id"],
        },
    },
    {
        "name": "blackboard_add",
        "description": "Append a blackboard entry.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entry_id": {"type": "string"},
                "kind": {
                    "type": "string",
                    "enum": ["question", "finding", "consultation", "decision"],
                },
                "author_agent": {"type": "string"},
                "payload": {"type": "object"},
                "parent_id": {"type": "string"},
                "model_profile": {"type": "string"},
            },
            "required": ["entry_id", "kind", "author_agent", "payload"],
        },
    },
    {
        "name": "blackboard_claim",
        "description": "Lease an open entry to one owner.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entry_id": {"type": "string"},
                "owner": {"type": "string"},
                "ttl_seconds": {"type": "integer", "default": 60, "minimum": 1},
            },
            "required": ["entry_id", "owner"],
        },
    },
    {
        "name": "blackboard_release",
        "description": "Return a claimed entry to open.",
        "inputSchema": {
            "type": "object",
            "properties": {"entry_id": {"type": "string"}},
            "required": ["entry_id"],
        },
    },
    {
        "name": "blackboard_resolve",
        "description": "Resolve an entry and merge a payload.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entry_id": {"type": "string"},
                "payload": {"type": "object"},
            },
            "required": ["entry_id", "payload"],
        },
    },
    {
        "name": "blackboard_abandon",
        "description": "Abandon an entry with a reason.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entry_id": {"type": "string"},
                "reason": {"type": "string"},
            },
            "required": ["entry_id", "reason"],
        },
    },
    {
        "name": "blackboard_expire",
        "description": "Return expired leases to open.",
        "inputSchema": {"type": "object", "properties": {}, "required": []},
    },
]


def _connect(db_path: Path) -> sqlite3.Connection:
    """Open a read-only-ish corpus connection."""
    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    return connection


class McpService:
    """Tool dispatch backed by the corpus database and one run's blackboard."""

    def __init__(self, db_path: Path, blackboard: Blackboard):
        self.db_path = Path(db_path)
        self.blackboard = blackboard
        self._lock = threading.Lock()

    def _rows(self, sql: str, values: tuple[object, ...]) -> list[dict[str, object]]:
        """Run one corpus query and return dictionaries."""
        connection = _connect(self.db_path)
        try:
            rows = connection.execute(sql, values).fetchall()
            return [dict(row) for row in rows]
        finally:
            connection.close()

    def call(self, name: str, arguments: dict[str, Any]) -> object:
        """Dispatch one tool call."""
        with self._lock:
            if name == "corpus_counts":
                return self._rows(
                    """
                    SELECT corpus, strong_base, COUNT(*) AS occurrences
                    FROM token
                    WHERE strong_base IN ('H7307', 'H7308', 'G4151')
                    GROUP BY corpus, strong_base
                    ORDER BY corpus, strong_base
                    """,
                    (),
                )
            if name == "search_occurrences":
                clauses = ["strong_base IN ('H7307', 'H7308', 'G4151')"]
                values: list[object] = []
                if arguments.get("strong_base"):
                    clauses.append("strong_base = ?")
                    values.append(str(arguments["strong_base"]))
                if arguments.get("book"):
                    clauses.append("book = ?")
                    values.append(str(arguments["book"]))
                limit = min(200, max(1, int(arguments.get("limit", 20))))
                values.append(limit)
                return self._rows(
                    f"""
                    SELECT occ_key, corpus, book, chapter, verse, ref, ref_org,
                           surface, normalized, strong_base, strong_disambig
                    FROM token
                    WHERE {' AND '.join(clauses)}
                    ORDER BY corpus, ref_org, word, id
                    LIMIT ?
                    """,
                    tuple(values),
                )
            if name == "get_passage":
                passage_id = str(arguments["passage_id"])
                rows = self._rows(
                    """
                    SELECT id, corpus, book, start_ref, end_ref, clause_ids,
                           context_source, token_count, text
                    FROM passage WHERE id = ?
                    """,
                    (passage_id,),
                )
                if not rows:
                    raise KeyError(f"unknown passage: {passage_id}")
                passage = rows[0]
                passage["occurrence_ids"] = [
                    row["occ_key"]
                    for row in self._rows(
                        "SELECT occ_key FROM occurrence_passage WHERE passage_id = ? "
                        "ORDER BY occ_key",
                        (passage_id,),
                    )
                ]
                return passage
            if name == "get_coverage":
                clauses: list[str] = []
                values: list[object] = []
                if arguments.get("witness_id"):
                    clauses.append("witness_id = ?")
                    values.append(str(arguments["witness_id"]))
                if arguments.get("book"):
                    clauses.append("book = ?")
                    values.append(str(arguments["book"]))
                limit = min(500, max(1, int(arguments.get("limit", 50))))
                values.append(limit)
                where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
                return self._rows(
                    f"""
                    SELECT witness_id, book, chapter, verses_present,
                           verses_lacunose, verses_absent, verses_total
                    FROM witness_coverage {where}
                    ORDER BY witness_id, book, chapter
                    LIMIT ?
                    """,
                    tuple(values),
                )
            if name == "get_readings":
                occurrence_id = str(arguments["occurrence_id"])
                return self._rows(
                    """
                    SELECT wa.witness_id, wa.base_occ_key, wa.reading, wa.method,
                           wa.confidence, wt.surface, wt.normalized
                    FROM witness_alignment wa
                    LEFT JOIN witness_token wt ON wt.id = wa.witness_token_id
                    WHERE wa.base_occ_key = ?
                    ORDER BY wa.witness_id
                    """,
                    (occurrence_id,),
                )
            if name == "blackboard_list":
                kind = arguments.get("kind")
                status = arguments.get("status")
                entries = self.blackboard.entries(
                    kind=kind,  # type: ignore[arg-type]
                    status=status,  # type: ignore[arg-type]
                )
                return [entry.model_dump(mode="json") for entry in entries]
            if name == "blackboard_get":
                entry = self.blackboard.get(str(arguments["entry_id"]))
                if entry is None:
                    raise KeyError(f"unknown entry: {arguments['entry_id']}")
                return entry.model_dump(mode="json")
            if name == "blackboard_add":
                payload = arguments["payload"]
                if not isinstance(payload, dict):
                    raise ValueError("payload must be an object")
                entry = self.blackboard.add(
                    entry_id=str(arguments["entry_id"]),
                    kind=str(arguments["kind"]),  # type: ignore[arg-type]
                    author_agent=str(arguments["author_agent"]),
                    payload=payload,
                    parent_id=arguments.get("parent_id"),
                    model_profile=arguments.get("model_profile"),
                )
                return entry.model_dump(mode="json")
            if name == "blackboard_claim":
                return self.blackboard.claim(
                    str(arguments["entry_id"]),
                    str(arguments["owner"]),
                    int(arguments.get("ttl_seconds", 60)),
                )
            if name == "blackboard_release":
                return self.blackboard.release(str(arguments["entry_id"])).model_dump(
                    mode="json"
                )
            if name == "blackboard_resolve":
                payload = arguments["payload"]
                if not isinstance(payload, dict):
                    raise ValueError("payload must be an object")
                return self.blackboard.resolve(
                    str(arguments["entry_id"]), payload
                ).model_dump(mode="json")
            if name == "blackboard_abandon":
                return self.blackboard.abandon(
                    str(arguments["entry_id"]), str(arguments["reason"])
                ).model_dump(mode="json")
            if name == "blackboard_expire":
                return {"expired": self.blackboard.expire_leases()}
        raise KeyError(f"unknown tool: {name}")


def _result(value: object) -> dict[str, object]:
    """Wrap a tool value as MCP content."""
    return {
        "content": [
            {
                "type": "text",
                "text": json.dumps(value, sort_keys=True, default=str),
            }
        ],
        "isError": False,
    }


def handle_request(service: McpService, request: dict[str, Any]) -> dict[str, Any] | None:
    """Handle one JSON-RPC request and return a response, or ``None`` for notifications."""
    request_id = request.get("id")
    method = request.get("method")
    params = request.get("params") or {}
    if method == "initialize":
        result: object = {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {"tools": {}},
            "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
        }
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        name = params.get("name")
        arguments = params.get("arguments") or {}
        try:
            value = service.call(str(name), dict(arguments))
            result = _result(value)
        except Exception as exc:  # noqa: BLE001 - surface tool errors to the client
            result = {
                "content": [{"type": "text", "text": str(exc)}],
                "isError": True,
            }
    elif method in {"notifications/initialized", "notifications/cancelled"}:
        return None
    else:
        if request_id is None:
            return None
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "error": {"code": -32601, "message": f"method not found: {method}"},
        }
    if request_id is None:
        return None
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def serve_stdio(service: McpService) -> None:
    """Serve newline-delimited JSON-RPC on stdin/stdout."""
    for line in sys.stdin:
        stripped = line.strip()
        if not stripped:
            continue
        try:
            request = json.loads(stripped)
        except json.JSONDecodeError:
            response: dict[str, Any] | None = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": "parse error"},
            }
        else:
            response = handle_request(service, request)
        if response is not None:
            sys.stdout.write(json.dumps(response, sort_keys=True) + "\n")
            sys.stdout.flush()


def serve_http(service: McpService, host: str, port: int) -> None:
    """Serve JSON-RPC over HTTP on ``POST /mcp``."""

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802 - required by the base class
            if self.path in {"/health", "/"}:
                body = json.dumps({"status": "ok", "server": SERVER_NAME}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            else:
                self.send_error(404)

        def do_POST(self) -> None:  # noqa: N802 - required by the base class
            if self.path not in {"/mcp", "/"}:
                self.send_error(404)
                return
            length = int(self.headers.get("Content-Length", "0"))
            payload = self.rfile.read(length)
            try:
                request = json.loads(payload.decode("utf-8"))
            except json.JSONDecodeError:
                response: dict[str, Any] | None = {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": -32700, "message": "parse error"},
                }
            else:
                response = handle_request(service, request)
            if response is None:
                self.send_response(204)
                self.end_headers()
                return
            body = json.dumps(response, sort_keys=True).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_args: object) -> None:
            return

    server = ThreadingHTTPServer((host, port), Handler)
    try:
        server.serve_forever()
    finally:
        server.server_close()

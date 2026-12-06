#!/usr/bin/env python3
"""
CardioSynth v7.1 — Localhost-Only MCP Streamable HTTP Gateway (MCP 2025-03-26 Spec)
===================================================================================
Provides a single `/mcp` JSON-RPC 2.0 POST endpoint bound strictly to `127.0.0.1`
with mandatory `Origin` header validation (preventing DNS rebinding attacks), 1 MiB
payload ceiling, CORS preflight (`OPTIONS`), RFC 9728 OAuth 2.1 resource metadata
(`GET /.well-known/oauth-protected-resource`), and full JSON Schema dispatch across
all 36 tools from the 4 scoped CardioSynth FastMCP servers.
"""

from __future__ import annotations

import inspect
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[1]
for _p in (str(_ROOT), str(_ROOT / "scripts"), str(_ROOT / "mcp_servers")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import cardio_dicom_prep_mcp as dicom_srv    # noqa: E402
import cardio_holter_live_mcp as holter_srv  # noqa: E402
import cardio_pro_stage_mcp as stage_srv     # noqa: E402
import cardio_synth_core_mcp as core_srv     # noqa: E402
import p3_stage_haptics_aesthetics as p3     # noqa: E402

ALLOWED_ORIGINS = ("http://localhost", "http://127.0.0.1")
MAX_BODY_BYTES = 1_048_576  # 1 MiB JSON-RPC payload ceiling


def _annotation_to_json_type(ann: Any) -> str:
    txt = str(ann).lower()
    if "bool" in txt:
        return "boolean"
    if "int" in txt:
        return "integer"
    if "float" in txt:
        return "number"
    if "list" in txt:
        return "array"
    return "string"


def _build_tool_schema(fn: Any) -> dict[str, Any]:
    sig = inspect.signature(fn)
    props: dict[str, Any] = {}
    required: list[str] = []
    for pname, param in sig.parameters.items():
        props[pname] = {"type": _annotation_to_json_type(param.annotation)}
        if param.default is inspect.Parameter.empty:
            required.append(pname)
    return {
        "name": fn.__name__,
        "description": (inspect.getdoc(fn) or fn.__name__).splitlines()[0],
        "inputSchema": {
            "type": "object",
            "properties": props,
            "required": required,
        },
    }


DISPATCH_TABLE: dict[str, Any] = {}
TOOL_SCHEMAS: list[dict[str, Any]] = []
for _srv in (core_srv, dicom_srv, holter_srv, stage_srv):
    for _tool_fn in getattr(_srv.mcp, "tools", []):
        DISPATCH_TABLE[_tool_fn.__name__] = _tool_fn
        TOOL_SCHEMAS.append(_build_tool_schema(_tool_fn))
TOOL_SCHEMAS.sort(key=lambda item: item["name"])


def validate_origin_header(origin: str | None) -> bool:
    """Enforce MCP Streamable HTTP Origin validation against DNS rebinding."""
    if not origin:
        return False
    clean = origin.strip().lower()
    return any(clean == prefix or clean.startswith(prefix + ":") for prefix in ALLOWED_ORIGINS)


def handle_jsonrpc_payload(payload: dict[str, Any]) -> dict[str, Any]:
    req_id = payload.get("id")
    method = payload.get("method")
    params = payload.get("params") or {}
    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": "2025-03-26",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "cardiosynth-streamable-http", "version": "7.1.0"},
            },
        }
    if method == "notifications/initialized":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOL_SCHEMAS}}
    if method == "tools/call":
        name = params.get("name")
        args = params.get("arguments") or {}
        fn = DISPATCH_TABLE.get(name)
        if fn is None:
            return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Unknown tool: {name}"}}
        try:
            res_text = fn(**args)
            return {"jsonrpc": "2.0", "id": req_id, "result": {"content": [{"type": "text", "text": res_text}]}}
        except Exception as exc:
            return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32000, "message": str(exc)}}
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Unsupported method: {method}"}}


class _MCPHandler(BaseHTTPRequestHandler):
    def do_OPTIONS(self) -> None:
        origin = self.headers.get("Origin")
        if not validate_origin_header(origin):
            self.send_error(403, "Forbidden Origin (DNS rebinding protection)")
            return
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", origin)
        self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.send_header("Access-Control-Max-Age", "600")
        self.end_headers()

    def do_GET(self) -> None:
        if self.path == "/.well-known/oauth-protected-resource":
            meta = json.dumps({
                "resource": "https://cardiosynth.local/mcp",
                "bearer_methods_supported": ["header"],
                "scopes_supported": ["cardio:synth"],
            }).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(meta)))
            self.end_headers()
            self.wfile.write(meta)
            return
        self.send_error(404, "Use POST /mcp or GET /.well-known/oauth-protected-resource")

    def do_POST(self) -> None:
        if self.path != "/mcp":
            self.send_error(404, "Use /mcp endpoint")
            return
        origin = self.headers.get("Origin")
        if not validate_origin_header(origin):
            self.send_error(403, "Forbidden Origin (DNS rebinding protection)")
            return
        oauth_secret = os.environ.get("CARDIOSYNTH_OAUTH_SECRET", "").strip()
        if oauth_secret:
            ok_auth, reason = p3.validate_oauth21_bearer_token(
                self.headers.get("Authorization"), oauth_secret, "https://cardiosynth.local/mcp"
            )
            if not ok_auth:
                self.send_error(401, f"Unauthorized (OAuth 2.1): {reason}")
                return
        try:
            length = int(self.headers.get("Content-Length", "-1"))
        except ValueError:
            self.send_error(400, "Invalid Content-Length header")
            return
        if length < 0:
            self.send_error(400, "Missing Content-Length header")
            return
        if length > MAX_BODY_BYTES:
            self.send_error(413, f"Payload exceeds {MAX_BODY_BYTES} byte limit")
            return
        body = json.loads(self.rfile.read(length).decode("utf-8"))
        resp = handle_jsonrpc_payload(body)
        out = json.dumps(resp).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", origin)
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def log_message(self, fmt: str, *args: Any) -> None:
        print(f"[MCP-HTTP] {fmt % args}", file=sys.stderr)


if __name__ == "__main__":
    host, port = "127.0.0.1", 8765  # Strictly localhost-bound per MCP security spec
    print(f"Serving CardioSynth v7.1 Streamable HTTP MCP ({len(DISPATCH_TABLE)} tools) on http://{host}:{port}/mcp", file=sys.stderr)
    ThreadingHTTPServer((host, port), _MCPHandler).serve_forever()

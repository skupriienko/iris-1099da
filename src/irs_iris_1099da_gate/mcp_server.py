"""MCP 2026-07-28 stdio JSON-RPC 2.0 server for irs-iris-1099da-gate."""

from __future__ import annotations

import json
import sys
from decimal import Decimal, InvalidOperation
from typing import Any, BinaryIO, cast

from irs_iris_1099da_gate.engine import (
    BACKUP_WITHHOLDING_RATE,
    ENGINE_VERSION,
    WITHHOLDING_TOLERANCE,
    parse_iris_json,
    parse_iris_xml,
    validate_cusip,
    validate_dti,
    validate_tin,
    validate_transmission,
    verify_receipt,
)
from irs_iris_1099da_gate.license_guard import LicenseError, require_license
from irs_iris_1099da_gate.models import TINType

MCP_PROTOCOL_VERSION = "2026-07-28"
MAX_MESSAGE_BYTES = 4 * 1024 * 1024  # 4 MiB frame guard

TOOLS_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_1099da_transmission",
        "description": (
            "Validate an IRS IRIS Pub 5719 / Form 1099-DA XML or JSON transmission "
            "and return findings plus a canonical SHA-256 audit receipt."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "payload": {"type": "string", "description": "XML or JSON transmission text."},
                "format": {
                    "type": "string",
                    "enum": ["auto", "xml", "json"],
                    "default": "auto",
                },
            },
            "required": ["payload"],
        },
    },
    {
        "name": "validate_tin",
        "description": "Validate US TIN (EIN, SSN, ITIN, ATIN) format and IRS prefix rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tin": {"type": "string"},
                "kind": {
                    "type": "string",
                    "enum": ["UNKNOWN", "EIN", "SSN", "ITIN", "ATIN"],
                    "default": "UNKNOWN",
                },
            },
            "required": ["tin"],
        },
    },
    {
        "name": "validate_asset_identifier",
        "description": "Validate a Box 1a ISO 24165 DTI or CUSIP identifier check digit.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "code": {"type": "string"},
                "scheme": {"type": "string", "enum": ["DTI", "CUSIP"], "default": "DTI"},
            },
            "required": ["code"],
        },
    },
    {
        "name": "reconcile_backup_withholding",
        "description": "Reconcile Box 4 IRC 3406 24% backup withholding against Box 1f proceeds.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "gross_proceeds": {"type": "string"},
                "federal_tax_withheld": {"type": "string"},
                "backup_withholding_required": {"type": "boolean", "default": True},
            },
            "required": ["gross_proceeds", "federal_tax_withheld"],
        },
    },
    {
        "name": "verify_audit_receipt",
        "description": "Verify a canonical SHA-256 audit receipt against a 1099-DA transmission.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "payload": {"type": "string"},
                "expected_sha256": {"type": "string"},
                "format": {
                    "type": "string",
                    "enum": ["auto", "xml", "json"],
                    "default": "auto",
                },
            },
            "required": ["payload", "expected_sha256"],
        },
    },
]


def _parse_payload(payload: str, fmt: str) -> Any:
    resolved = fmt
    if resolved == "auto":
        resolved = "xml" if payload.lstrip().startswith("<") else "json"
    if resolved == "xml":
        return parse_iris_xml(payload)
    if resolved == "json":
        obj = json.loads(payload)
        if not isinstance(obj, dict):
            raise ValueError("JSON transmission root must be an object.")
        return parse_iris_json(obj)
    raise ValueError(f"Unsupported format: {fmt}")


def _call_tool(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    if name == "validate_1099da_transmission":
        payload = str(arguments["payload"])
        fmt = str(arguments.get("format", "auto"))
        tx = _parse_payload(payload, fmt)
        return validate_transmission(tx).to_dict()

    if name == "validate_tin":
        tin = str(arguments["tin"])
        kind = str(arguments.get("kind", "UNKNOWN")).upper()
        if kind not in {"UNKNOWN", "EIN", "SSN", "ITIN", "ATIN"}:
            raise ValueError(f"Unsupported TIN kind: {kind}")
        ok, normalized, reason = validate_tin(tin, cast(TINType, kind))
        return {"valid": ok, "normalized": normalized, "reason": reason}

    if name == "validate_asset_identifier":
        code = str(arguments["code"])
        scheme = str(arguments.get("scheme", "DTI")).upper()
        if scheme == "DTI":
            ok, reason = validate_dti(code)
        elif scheme == "CUSIP":
            ok, reason = validate_cusip(code)
        else:
            raise ValueError(f"Unsupported scheme: {scheme}")
        return {"valid": ok, "scheme": scheme, "code": code.strip().upper(), "reason": reason}

    if name == "reconcile_backup_withholding":
        try:
            proceeds = Decimal(str(arguments["gross_proceeds"]))
            withheld = Decimal(str(arguments["federal_tax_withheld"]))
        except (InvalidOperation, ValueError) as exc:
            raise ValueError(f"Invalid decimal amount: {exc}") from exc
        required = bool(arguments.get("backup_withholding_required", True))
        if proceeds < Decimal("0") or withheld < Decimal("0") or withheld > proceeds:
            return {
                "valid": False,
                "expected_withholding": "0.00",
                "difference": "0.00",
                "reason": "Amounts must be non-negative and withheld <= gross_proceeds.",
            }
        expected = (proceeds * BACKUP_WITHHOLDING_RATE).quantize(Decimal("0.01"))
        diff = abs(withheld - expected)
        ok = True if not required else diff <= WITHHOLDING_TOLERANCE
        reason = (
            "Backup withholding reconciled."
            if ok
            else f"Expected {expected:.2f} (24% of {proceeds:.2f}), got {withheld:.2f}."
        )
        return {
            "valid": ok,
            "expected_withholding": f"{expected:.2f}",
            "difference": f"{diff:.2f}",
            "reason": reason,
        }

    if name == "verify_audit_receipt":
        payload = str(arguments["payload"])
        expected_sha = str(arguments["expected_sha256"])
        fmt = str(arguments.get("format", "auto"))
        tx = _parse_payload(payload, fmt)
        report = validate_transmission(tx)
        verified = verify_receipt(tx, expected_sha)
        return {
            "verified": verified,
            "computed_sha256": report.receipt_sha256,
            "valid": report.valid,
        }

    raise KeyError(f"Unknown tool: {name}")


def handle_jsonrpc_request(request: dict[str, Any]) -> dict[str, Any] | None:
    """Process a single JSON-RPC 2.0 request and return a response dict (or None for notify)."""
    req_id = request.get("id")
    method = request.get("method")
    params = request.get("params") or {}

    if not isinstance(method, str):
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32600, "message": "Invalid Request: missing method."},
        }

    if method == "notifications/initialized":
        return None

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": MCP_PROTOCOL_VERSION,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {
                    "name": "irs-iris-1099da-gate-mcp",
                    "version": ENGINE_VERSION,
                },
            },
        }

    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}

    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS_SPEC}}

    if method == "tools/call":
        try:
            require_license()
        except LicenseError as exc:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32002, "message": str(exc)},
            }
        tool_name = params.get("name")
        arguments = params.get("arguments") or {}
        if not isinstance(tool_name, str) or not isinstance(arguments, dict):
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32602, "message": "Invalid tools/call parameters."},
            }
        try:
            result = _call_tool(tool_name, arguments)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(result)}],
                    "isError": False,
                },
            }
        except KeyError as exc:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32601, "message": str(exc)},
            }
        except (ValueError, TypeError, json.JSONDecodeError) as exc:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps({"error": str(exc)})}],
                    "isError": True,
                },
            }

    if req_id is None:
        return None
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def _read_framed_message(stream: BinaryIO) -> bytes | None:
    """Read either a Content-Length framed or newline-delimited message with 4 MiB guard."""
    first_line = stream.readline(MAX_MESSAGE_BYTES + 1)
    if not first_line:
        return None
    if len(first_line) > MAX_MESSAGE_BYTES:
        raise ValueError("Payload exceeds 4 MiB maximum message size.")

    stripped = first_line.strip()
    if not stripped:
        return b""

    if stripped.lower().startswith(b"content-length:"):
        _, _, len_val = stripped.partition(b":")
        content_length = int(len_val.strip())
        if content_length < 0 or content_length > MAX_MESSAGE_BYTES:
            raise ValueError(f"Content-Length {content_length} exceeds 4 MiB guard.")
        # Consume remaining headers until blank line
        while True:
            hdr = stream.readline(MAX_MESSAGE_BYTES + 1)
            if not hdr or hdr in {b"\r\n", b"\n"}:
                break
        body = stream.read(content_length)
        if len(body) != content_length:
            raise ValueError("Truncated Content-Length body.")
        return body

    return stripped


def serve_stdio(
    stdin: BinaryIO | None = None,
    stdout: BinaryIO | None = None,
) -> int:
    """Run the MCP 2026-07-28 stdio JSON-RPC 2.0 loop."""
    in_stream = stdin or sys.stdin.buffer
    out_stream = stdout or sys.stdout.buffer

    while True:
        try:
            raw = _read_framed_message(in_stream)
        except ValueError as exc:
            err_resp = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32600, "message": str(exc)},
            }
            out_stream.write((json.dumps(err_resp) + "\n").encode("utf-8"))
            out_stream.flush()
            continue

        if raw is None:
            break
        if not raw:
            continue

        try:
            req = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            err_resp = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": f"Parse error: {exc}"},
            }
            out_stream.write((json.dumps(err_resp) + "\n").encode("utf-8"))
            out_stream.flush()
            continue

        if not isinstance(req, dict):
            err_resp = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32600, "message": "Invalid Request: expected JSON object."},
            }
            out_stream.write((json.dumps(err_resp) + "\n").encode("utf-8"))
            out_stream.flush()
            continue

        resp = handle_jsonrpc_request(req)
        if resp is not None:
            out_stream.write((json.dumps(resp) + "\n").encode("utf-8"))
            out_stream.flush()

    return 0


def main() -> int:
    """MCP server CLI entrypoint."""
    return serve_stdio()


if __name__ == "__main__":
    raise SystemExit(main())

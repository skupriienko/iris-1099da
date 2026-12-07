"""Fuzz tests for XML/JSON parsers, TIN, DTI, CUSIP, and MCP framing."""

from __future__ import annotations

import io
import random
import string

import pytest

from irs_iris_1099da_gate.engine import parse_iris_xml, validate_cusip, validate_dti, validate_tin
from irs_iris_1099da_gate.mcp_server import MAX_MESSAGE_BYTES, serve_stdio


def test_fuzz_malformed_xml_never_crashes_unhandled() -> None:
    rng = random.Random(1234)
    alphabet = string.ascii_letters + string.digits + "<>/?!=\"' \n\t"
    for _ in range(40):
        payload = "".join(rng.choice(alphabet) for _ in range(rng.randint(1, 200)))
        with pytest.raises(ValueError):
            parse_iris_xml(payload)


def test_fuzz_arbitrary_tin_dti_cusip_strings() -> None:
    rng = random.Random(5678)
    for _ in range(60):
        s = "".join(rng.choice(string.printable) for _ in range(rng.randint(0, 20)))
        assert isinstance(validate_tin(s)[0], bool)
        assert isinstance(validate_dti(s)[0], bool)
        assert isinstance(validate_cusip(s)[0], bool)


def test_fuzz_mcp_oversized_frame_rejected_with_jsonrpc_error() -> None:
    oversized = b"x" * (MAX_MESSAGE_BYTES + 16) + b"\n"
    in_buf = io.BytesIO(oversized)
    out_buf = io.BytesIO()
    serve_stdio(stdin=in_buf, stdout=out_buf)
    output = out_buf.getvalue().decode("utf-8")
    assert '"error"' in output
    assert "4 MiB" in output

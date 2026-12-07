"""Command-line interface for irs-iris-1099da-gate."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import cast

from irs_iris_1099da_gate.engine import (
    ENGINE_VERSION,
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


def _load_transmission(path: Path, fmt: str) -> object:
    raw = path.read_text(encoding="utf-8")
    resolved = fmt
    if resolved == "auto":
        resolved = "xml" if raw.lstrip().startswith("<") else "json"
    if resolved == "xml":
        return parse_iris_xml(raw)
    if resolved == "json":
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError("JSON transmission root must be an object.")
        return parse_iris_json(data)
    raise ValueError(f"Unsupported format: {fmt}")


def build_parser() -> argparse.ArgumentParser:
    """Build the CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="irs-iris-1099da-gate",
        description="US IRS IRIS Pub 5719 / Form 1099-DA Digital Asset Broker Gate",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {ENGINE_VERSION}")

    sub = parser.add_subparsers(dest="command", required=True)

    p_val = sub.add_parser("validate", help="Validate a 1099-DA XML or JSON file.")
    p_val.add_argument("file", type=Path, help="Path to XML or JSON transmission file.")
    p_val.add_argument(
        "--format",
        choices=["auto", "xml", "json"],
        default="auto",
        help="Input file format (default: auto).",
    )

    p_tin = sub.add_parser("check-tin", help="Validate an EIN, SSN, ITIN, or ATIN.")
    p_tin.add_argument("tin", help="TIN string to validate.")
    p_tin.add_argument(
        "--kind",
        choices=["UNKNOWN", "EIN", "SSN", "ITIN", "ATIN"],
        default="UNKNOWN",
        help="TIN kind (default: UNKNOWN).",
    )

    p_asset = sub.add_parser("check-asset", help="Validate an ISO 24165 DTI or CUSIP.")
    p_asset.add_argument("code", help="Asset identifier code.")
    p_asset.add_argument(
        "--scheme",
        choices=["DTI", "CUSIP"],
        default="DTI",
        help="Identifier scheme (default: DTI).",
    )

    p_rcpt = sub.add_parser("verify-receipt", help="Verify canonical SHA-256 receipt.")
    p_rcpt.add_argument("file", type=Path, help="Path to XML or JSON transmission file.")
    p_rcpt.add_argument("sha256", help="Expected 64-char hex SHA-256 receipt.")
    p_rcpt.add_argument(
        "--format",
        choices=["auto", "xml", "json"],
        default="auto",
        help="Input file format (default: auto).",
    )

    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint."""
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        require_license()
    except LicenseError as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 2

    if args.command == "validate":
        try:
            tx = _load_transmission(args.file, args.format)
            from irs_iris_1099da_gate.models import IrisTransmission

            report = validate_transmission(cast(IrisTransmission, tx))
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            print(json.dumps({"valid": False, "error": str(exc)}))
            return 1
        print(json.dumps(report.to_dict(), indent=2))
        return 0 if report.valid else 1

    if args.command == "check-tin":
        ok, normalized, reason = validate_tin(args.tin, cast(TINType, args.kind))
        print(json.dumps({"valid": ok, "normalized": normalized, "reason": reason}))
        return 0 if ok else 1

    if args.command == "check-asset":
        if args.scheme == "DTI":
            ok, reason = validate_dti(args.code)
        else:
            ok, reason = validate_cusip(args.code)
        print(json.dumps({"valid": ok, "scheme": args.scheme, "reason": reason}))
        return 0 if ok else 1

    if args.command == "verify-receipt":
        try:
            tx = _load_transmission(args.file, args.format)
            from irs_iris_1099da_gate.models import IrisTransmission

            verified = verify_receipt(cast(IrisTransmission, tx), args.sha256)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            print(json.dumps({"verified": False, "error": str(exc)}))
            return 1
        print(json.dumps({"verified": verified}))
        return 0 if verified else 1

    return 1


if __name__ == "__main__":
    raise SystemExit(main())

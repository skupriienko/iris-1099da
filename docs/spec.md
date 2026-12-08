# `iris-1099da` Specification (v0.1.1)

## Overview

Eliminate IRS IRIS Form 1099-DA schema rejections and TIN penalties before tax filing. Validates Pub 5719 XML, TIN/CUSIP/DTI check digits, and cost-basis/gross-proceeds reconciliation.

## Problem Statement

Digital asset brokers face IRS IRIS transmission rejections and $330+ per-return TIN/math penalties when Form 1099-DA XML files contain invalid CUSIP/DTI check characters, mismatched cost-basis totals, or malformed TINs.

## Public Python API (`iris_1099da`)

- `ENGINE_VERSION`
- `AssetCodeScheme`
- `Form1099DARecord`
- `GateReport`
- `HoldingPeriod`
- `IrisTransmission`
- `LicenseError`
- `LicenseStatus`
- `Severity`
- `TINType`
- `ValidationFinding`
- `check_license`
- `compute_canonical_receipt`
- `compute_cusip_check_digit`
- `compute_dti_check_char`
- `parse_iris_json`
- `parse_iris_xml`
- `require_license`
- `validate_cusip`
- `validate_dti`
- `validate_tin`
- `validate_transmission`
- `verify_receipt`

## CLI Interface

Primary entrypoint: `iris-1099da`

Subcommands:

- `validate`
- `check-tin`
- `check-asset`
- `verify-receipt`

Exit codes:
- `0`: Validation passed or informational command succeeded.
- `1`: Validation failed (errors detected) or invalid arguments.

## MCP Server

Run `iris-1099da-mcp` for stdio Model Context Protocol integration.

## Security & Determinism

- Zero `#![forbid(unsafe_code)]` violations across Python and Rust sources.
- Zero hardcoded credentials or secret tokens.
- Offline-first deterministic validation by default.

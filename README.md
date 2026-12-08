# `iris-1099da`

![Version](https://img.shields.io/badge/version-0.1.1-blue)
[![License: Apache-2.0](https://img.shields.io/badge/License-Apache--2.0-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-blue.svg)](https://www.python.org/downloads/)

**US IRS IRIS Pub 5719 / Form 1099-DA Gate** — Eliminate IRS IRIS Form 1099-DA schema rejections and TIN penalties before tax filing. Validates Pub 5719 XML, TIN/CUSIP/DTI check digits, and cost-basis/gross-proceeds reconciliation.

## Why This Exists

Digital asset brokers face IRS IRIS transmission rejections and $330+ per-return TIN/math penalties when Form 1099-DA XML files contain invalid CUSIP/DTI check characters, mismatched cost-basis totals, or malformed TINs.

## Quickstart & Verified Examples

Install editable or from source in Python 3.11+:

```bash
pip install -e .
iris-1099da --help
python examples/quickstart.py
```

Key capabilities:

- **Zero Runtime Python Dependencies:** Runs on Python `>=3.11` standard library.
- **Deterministic Validation:** Repeatable pass/fail outputs suited for CI/CD gates and pre-flight audits.
- **MCP Server (`iris-1099da-mcp`):** Exposes deterministic validation tools over stdio MCP.

## Technical Architecture & Specialist Reference

See [docs/spec.md](docs/spec.md) for the full technical specification, schema rules, and exit codes.

- `src/iris_1099da/__init__.py`: Public Python API (23 exported symbols).
- `src/iris_1099da/cli.py`: CLI entrypoint supporting `validate, check-tin, check-asset, verify-receipt` subcommands.
- `src/iris_1099da/mcp_server.py`: Stdio MCP server entrypoint (`iris-1099da-mcp`).
- `examples/quickstart.py`: Runnable end-to-end verification script.
- `tests/`: Unit, integration, property, and mutation/fuzz test suites.

## When NOT to Use

- **Not an IRS IRIS A2A Submitter:** Validates XML and reconciliation rules locally; it does not transmit returns to the IRS IRIS gateway.
- **Not a Tax Basis Accounting Engine:** Audits generated 1099-DA records rather than computing FIFO/HIFO lot matching from raw exchange trades.
- **Not Tax Advice:** Technical pre-flight validation does not replace CPA or tax-counsel review.

## Maintainer

Serhii Kupriienko (@skupriienko) — https://github.com/skupriienko · https://skupriienko.github.io/
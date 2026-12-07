# irs-iris-1099da-gate

Zero-dependency US **IRS IRIS Publication 5719 / Form 1099-DA** Digital Asset Broker XML & TIN/CUSIP/DTI/Cost-Basis/Gross-Proceeds Reconciliation Gate.

## Features

- **Zero Runtime Dependencies**: Pure Python `>=3.11` standard library (`decimal`, `xml.etree.ElementTree`, `hashlib`, `json`, `hmac`).
- **7 Deterministic Reconciliation Rules**:
  1. `RULE-01-TIN-EIN`: Payer EIN (`XX-XXXXXXX`) and Recipient TIN (SSN / ITIN / EIN) format & IRS prefix validation.
  2. `RULE-02-DTI-CUSIP`: Box 1a asset identifier validation for **ISO 24165 DTI** (9-char check-digit) and **CUSIP** (9-char Mod-10 check-digit).
  3. `RULE-03-PROCEEDS-BASIS`: Box 1c–1g arithmetic (`units > 0`, `gross_proceeds >= 0`, `cost_basis >= 0`), date ordering (`date_acquired <= date_sold` within `tax_year`), gain/loss reconciliation (`±$0.01`), and holding period (`SHORT` vs `LONG`).
  4. `RULE-04-COVERED-SECURITY`: Covered vs. non-covered security consistency (`date_acquired`, `cost_basis`, and `basis_reported_to_irs` alignment, 2026-01-01 covered basis effective date).
  5. `RULE-05-BACKUP-WITHHOLDING`: Box 4 IRC §3406 24% backup withholding reconciliation against `gross_proceeds` and TIN/B-Notice status.
  6. `RULE-06-IRIS-XML-SCHEMA`: XXE-safe IRS IRIS Pub 5719 XML transmission parsing, header validation, and record-count reconciliation.
  7. `RULE-07-CANONICAL-RECEIPT`: Deterministic canonical SHA-256 audit receipt generation and verification.
- **MCP 2026-07-28 Stdio Server**: JSON-RPC 2.0 server (`irs-iris-1099da-gate-mcp`) with 4 MiB payload guard and 5 domain tools.

## CLI Usage

```bash
# Validate an IRS IRIS Form 1099-DA XML or JSON file
irs-iris-1099da-gate validate path/to/1099da.xml

# Validate a TIN / EIN
irs-iris-1099da-gate check-tin 12-3456789 --kind EIN

# Validate an ISO 24165 DTI or CUSIP
irs-iris-1099da-gate check-asset 4H95J0R2X --scheme DTI

# Start MCP stdio server
irs-iris-1099da-gate-mcp
```

## Verification

```bash
PYTHONPATH=src pytest -W error
ruff check .
mypy --strict src
```

## Licensing

Open-Core Dual-Contour Model: Apache-2.0 (`LICENSE`) for the core CLI/library, and Common Paper v1.0 (`LICENSE-COMMERCIAL.md`) for commercial enterprise gateway usage.

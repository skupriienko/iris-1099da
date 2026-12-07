---
name: irs-iris-1099da-gate
description: Validate US IRS IRIS Pub 5719 Form 1099-DA XML/JSON filings, TIN/EIN, ISO 24165 DTI, CUSIP, cost-basis/proceeds, and backup withholding.
---

# irs-iris-1099da-gate Skill

Zero-dependency pre-flight reconciliation gate for US **IRS IRIS Publication 5719 / Form 1099-DA** (Digital Asset Proceeds From Broker Transactions).

## Commands

- `irs-iris-1099da-gate validate <file>` — Validate XML or JSON 1099-DA transmission and emit JSON report with canonical SHA-256 receipt.
- `irs-iris-1099da-gate check-tin <tin> --kind EIN|SSN|ITIN|AUTO` — Validate Payer/Recipient TIN format and IRS prefix rules.
- `irs-iris-1099da-gate check-asset <code > --scheme DTI|CUSIP` — Validate ISO 24165 DTI or CUSIP check digit.
- `irs-iris-1099da-gate-mcp` — Run MCP 2026-07-28 stdio JSON-RPC 2.0 server (4 MiB frame guard).

## Deterministic Rules

1. `RULE-01-TIN-EIN`: Payer EIN and Recipient SSN/ITIN/EIN format and disallowed IRS prefix checks.
2. `RULE-02-DTI-CUSIP`: Box 1a ISO 24165 DTI (9-char check digit) and CUSIP (9-char Mod-10) validation.
3. `RULE-03-PROCEEDS-BASIS`: Box 1c–1g units, proceeds, cost basis, gain/loss (`±$0.01`), date ordering, and `SHORT`/`LONG` holding period.
4. `RULE-04-COVERED-SECURITY`: Covered security (`>= 2026-01-01`) basis, acquisition date, and `basis_reported_to_irs` consistency.
5. `RULE-05-BACKUP-WITHHOLDING`: Box 4 IRC §3406 24% backup withholding reconciliation.
6. `RULE-06-IRIS-XML-SCHEMA`: XXE-safe IRS IRIS Pub 5719 XML structure and record count reconciliation.
7. `RULE-07-CANONICAL-RECEIPT`: Canonical SHA-256 audit receipt generation and verification.

## MCP Tools

- `validate_1099da_transmission`
- `validate_tin`
- `validate_asset_identifier`
- `reconcile_backup_withholding`
- `verify_audit_receipt`

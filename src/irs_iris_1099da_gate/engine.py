"""Deterministic IRS IRIS Pub 5719 / Form 1099-DA reconciliation engine."""

from __future__ import annotations

import hashlib
import hmac
import json
import re
import xml.etree.ElementTree as ET
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from irs_iris_1099da_gate.models import (
    AssetCodeScheme,
    Form1099DARecord,
    GateReport,
    HoldingPeriod,
    IrisTransmission,
    TINType,
    ValidationFinding,
)

ENGINE_VERSION = "0.1.0"
BACKUP_WITHHOLDING_RATE = Decimal("0.24")
GAIN_LOSS_TOLERANCE = Decimal("0.01")
WITHHOLDING_TOLERANCE = Decimal("0.02")
COVERED_BASIS_EFFECTIVE_DATE = date(2026, 1, 1)
MIN_TAX_YEAR = 2025
MAX_TAX_YEAR = 2099

# ISO 24165 DTI 30-character alphabet (digits + consonants, excluding A, E, I, O, U, Y)
DTI_ALPHABET = "0123456789BCDFGHJKLMNPQRSTVWXZ"
_DTI_INDEX: dict[str, int] = {ch: idx for idx, ch in enumerate(DTI_ALPHABET)}

# Disallowed IRS EIN two-digit prefixes
_INVALID_EIN_PREFIXES = frozenset(
    {
        "00",
        "07",
        "08",
        "09",
        "17",
        "18",
        "19",
        "28",
        "29",
        "49",
        "69",
        "70",
        "78",
        "79",
        "89",
        "96",
        "97",
    }
)

_ITIN_MIDDLE_VALID = frozenset(
    set(range(50, 66)) | set(range(70, 89)) | {90, 91, 92} | set(range(94, 100))
)

_XXE_PATTERN = re.compile(r"<!\s*(DOCTYPE|ENTITY)\b", re.IGNORECASE)


def _strip_tin(raw: str) -> str:
    return re.sub(r"[\s-]", "", raw.strip())


def validate_tin(tin: str, kind: TINType = "UNKNOWN") -> tuple[bool, str, str]:
    """Validate US TIN (EIN, SSN, ITIN, ATIN) format and IRS prefix constraints.

    Returns (is_valid, normalized_digits, reason).
    """
    digits = _strip_tin(tin)
    if len(digits) != 9 or not digits.isdigit():
        return (False, digits, "TIN must contain exactly 9 digits.")

    if len(set(digits)) == 1:
        return (False, digits, "TIN cannot consist of 9 identical digits.")

    resolved_kind: TINType = kind
    if resolved_kind == "UNKNOWN":
        if "-" in tin and tin.strip().index("-") == 2:
            resolved_kind = "EIN"
        elif digits.startswith("9"):
            resolved_kind = "ITIN"
        else:
            resolved_kind = "SSN"

    if resolved_kind == "EIN":
        prefix = digits[:2]
        if prefix in _INVALID_EIN_PREFIXES:
            return (False, digits, f"Invalid IRS EIN prefix: {prefix}.")
        return (True, f"{digits[:2]}-{digits[2:]}", "Valid EIN.")

    if resolved_kind == "SSN":
        area = int(digits[:3])
        group = int(digits[3:5])
        serial = int(digits[5:])
        if area == 0 or area == 666 or area >= 900:
            return (False, digits, f"Invalid SSN area number: {digits[:3]}.")
        if group == 0 or serial == 0:
            return (False, digits, "SSN group and serial numbers must be non-zero.")
        return (True, f"{digits[:3]}-{digits[3:5]}-{digits[5:]}", "Valid SSN.")

    if resolved_kind == "ITIN":
        if not digits.startswith("9"):
            return (False, digits, "ITIN must begin with 9.")
        middle = int(digits[3:5])
        if middle not in _ITIN_MIDDLE_VALID:
            return (False, digits, f"Invalid ITIN middle digits: {digits[3:5]}.")
        return (True, f"{digits[:3]}-{digits[3:5]}-{digits[5:]}", "Valid ITIN.")

    if resolved_kind == "ATIN":
        if not digits.startswith("9") or digits[3:5] != "93":
            return (False, digits, "ATIN must begin with 9 and have 93 in positions 4-5.")
        return (True, f"{digits[:3]}-{digits[3:5]}-{digits[5:]}", "Valid ATIN.")

    return (False, digits, f"Unsupported TIN type: {resolved_kind}.")


def compute_dti_check_char(body8: str) -> str:
    """Compute the deterministic ISO 24165-style base-30 weighted check character."""
    cleaned = body8.strip().upper()
    if len(cleaned) != 8 or any(ch not in _DTI_INDEX for ch in cleaned):
        raise ValueError("DTI body must be 8 characters from the ISO 24165 DTI alphabet.")
    base = len(DTI_ALPHABET)
    total = 0
    for idx, ch in enumerate(cleaned):
        val = _DTI_INDEX[ch]
        weight = 2 if idx % 2 == 1 else 1
        prod = val * weight
        total += (prod // base) + (prod % base)
    check_idx = (base - (total % base)) % base
    return DTI_ALPHABET[check_idx]


def validate_dti(code: str) -> tuple[bool, str]:
    """Validate a 9-character ISO 24165 Digital Token Identifier (DTI)."""
    cleaned = code.strip().upper()
    if len(cleaned) != 9:
        return (False, "ISO 24165 DTI must be exactly 9 characters.")
    if any(ch not in _DTI_INDEX for ch in cleaned):
        return (False, "DTI contains characters outside the ISO 24165 alphabet.")
    expected = compute_dti_check_char(cleaned[:8])
    if cleaned[8] != expected:
        return (False, f"Invalid DTI check character: expected {expected}, got {cleaned[8]}.")
    return (True, "Valid ISO 24165 DTI.")


def compute_cusip_check_digit(body8: str) -> str:
    """Compute the exact ANSI X9.6 CUSIP Mod-10 check digit for an 8-char body."""
    cleaned = body8.strip().upper()
    if len(cleaned) != 8:
        raise ValueError("CUSIP body must be exactly 8 characters.")
    total = 0
    for idx, ch in enumerate(cleaned):
        if ch.isdigit():
            val = int(ch)
        elif "A" <= ch <= "Z":
            val = ord(ch) - 55
        elif ch == "*":
            val = 36
        elif ch == "@":
            val = 37
        elif ch == "#":
            val = 38
        else:
            raise ValueError(f"Invalid CUSIP character: {ch!r}")
        if idx % 2 == 1:
            val *= 2
        total += (val // 10) + (val % 10)
    return str((10 - (total % 10)) % 10)


def validate_cusip(code: str) -> tuple[bool, str]:
    """Validate a 9-character CUSIP identifier using Mod-10 check digit."""
    cleaned = code.strip().upper()
    if len(cleaned) != 9:
        return (False, "CUSIP must be exactly 9 characters.")
    if not cleaned[8].isdigit():
        return (False, "CUSIP 9th character check digit must be numeric.")
    try:
        expected = compute_cusip_check_digit(cleaned[:8])
    except ValueError as exc:
        return (False, str(exc))
    if cleaned[8] != expected:
        return (False, f"Invalid CUSIP check digit: expected {expected}, got {cleaned[8]}.")
    return (True, "Valid CUSIP.")


def _one_year_anniversary(d: date) -> date:
    """Return the 1-year anniversary date, handling Feb 29 safely."""
    try:
        return d.replace(year=d.year + 1)
    except ValueError:
        # Feb 29 -> Feb 28 in non-leap year
        return d.replace(year=d.year + 1, day=28)


def _is_long_term(date_acquired: date, date_sold: date) -> bool:
    """Return True when holding period exceeds 1 year (IRC §1222)."""
    return date_sold > _one_year_anniversary(date_acquired)


def _check_record_rules(
    rec: Form1099DARecord,
    index: int,
    transmission_tax_year: int,
) -> list[ValidationFinding]:
    findings: list[ValidationFinding] = []

    # RULE-01-TIN-EIN
    payer_ok, _, payer_msg = validate_tin(rec.payer_tin, "EIN")
    if not payer_ok:
        findings.append(
            ValidationFinding(
                rule_id="RULE-01-TIN-EIN",
                severity="ERROR",
                field="payer_tin",
                message=f"Payer TIN invalid: {payer_msg}",
                record_index=index,
            )
        )

    if rec.recipient_tin.strip():
        rec_ok, _, rec_msg = validate_tin(rec.recipient_tin, rec.recipient_tin_type)
        if not rec_ok:
            findings.append(
                ValidationFinding(
                    rule_id="RULE-01-TIN-EIN",
                    severity="ERROR",
                    field="recipient_tin",
                    message=f"Recipient TIN invalid: {rec_msg}",
                    record_index=index,
                )
            )
    elif not rec.backup_withholding_required:
        findings.append(
            ValidationFinding(
                rule_id="RULE-01-TIN-EIN",
                severity="ERROR",
                field="recipient_tin",
                message="Missing recipient TIN without backup_withholding_required flag.",
                record_index=index,
            )
        )

    # RULE-02-DTI-CUSIP
    if rec.asset_code_scheme == "DTI":
        dti_ok, dti_msg = validate_dti(rec.asset_code)
        if not dti_ok:
            findings.append(
                ValidationFinding(
                    rule_id="RULE-02-DTI-CUSIP",
                    severity="ERROR",
                    field="asset_code",
                    message=f"Box 1a DTI invalid: {dti_msg}",
                    record_index=index,
                )
            )
    elif rec.asset_code_scheme == "CUSIP":
        cusip_ok, cusip_msg = validate_cusip(rec.asset_code)
        if not cusip_ok:
            findings.append(
                ValidationFinding(
                    rule_id="RULE-02-DTI-CUSIP",
                    severity="ERROR",
                    field="asset_code",
                    message=f"Box 1a CUSIP invalid: {cusip_msg}",
                    record_index=index,
                )
            )
    elif not rec.asset_code.strip():
        findings.append(
            ValidationFinding(
                rule_id="RULE-02-DTI-CUSIP",
                severity="ERROR",
                field="asset_code",
                message="Box 1a asset_code must not be empty.",
                record_index=index,
            )
        )

    if not rec.asset_name.strip():
        findings.append(
            ValidationFinding(
                rule_id="RULE-02-DTI-CUSIP",
                severity="ERROR",
                field="asset_name",
                message="Box 1b asset_name must not be empty.",
                record_index=index,
            )
        )

    # RULE-03-PROCEEDS-BASIS
    if rec.units <= Decimal("0"):
        findings.append(
            ValidationFinding(
                rule_id="RULE-03-PROCEEDS-BASIS",
                severity="ERROR",
                field="units",
                message="Box 1c units must be strictly positive.",
                record_index=index,
            )
        )
    if rec.gross_proceeds < Decimal("0"):
        findings.append(
            ValidationFinding(
                rule_id="RULE-03-PROCEEDS-BASIS",
                severity="ERROR",
                field="gross_proceeds",
                message="Box 1f gross_proceeds cannot be negative.",
                record_index=index,
            )
        )
    if rec.cost_basis is not None and rec.cost_basis < Decimal("0"):
        findings.append(
            ValidationFinding(
                rule_id="RULE-03-PROCEEDS-BASIS",
                severity="ERROR",
                field="cost_basis",
                message="Box 1g cost_basis cannot be negative.",
                record_index=index,
            )
        )
    if rec.accrued_market_discount < Decimal("0") or rec.wash_sale_loss_disallowed < Decimal("0"):
        findings.append(
            ValidationFinding(
                rule_id="RULE-03-PROCEEDS-BASIS",
                severity="ERROR",
                field="wash_sale_loss_disallowed",
                message="Market discount and wash sale adjustments cannot be negative.",
                record_index=index,
            )
        )
    if rec.date_sold.year != transmission_tax_year or rec.tax_year != transmission_tax_year:
        findings.append(
            ValidationFinding(
                rule_id="RULE-03-PROCEEDS-BASIS",
                severity="ERROR",
                field="date_sold",
                message=(
                    f"Box 1e date_sold ({rec.date_sold.isoformat()}) and record tax_year "
                    f"({rec.tax_year}) must match transmission tax_year ({transmission_tax_year})."
                ),
                record_index=index,
            )
        )
    if rec.date_acquired is not None:
        if rec.date_acquired > rec.date_sold:
            findings.append(
                ValidationFinding(
                    rule_id="RULE-03-PROCEEDS-BASIS",
                    severity="ERROR",
                    field="date_acquired",
                    message="Box 1d date_acquired cannot be after Box 1e date_sold.",
                    record_index=index,
                )
            )
        elif rec.holding_period != "UNKNOWN":
            expected_hp: HoldingPeriod = (
                "LONG" if _is_long_term(rec.date_acquired, rec.date_sold) else "SHORT"
            )
            if rec.holding_period != expected_hp:
                findings.append(
                    ValidationFinding(
                        rule_id="RULE-03-PROCEEDS-BASIS",
                        severity="ERROR",
                        field="holding_period",
                        message=(
                            f"Holding period mismatch: expected {expected_hp}, "
                            f"got {rec.holding_period}."
                        ),
                        record_index=index,
                    )
                )

    if rec.reported_gain_loss is not None and rec.cost_basis is not None:
        computed_gl = rec.gross_proceeds - rec.cost_basis + rec.wash_sale_loss_disallowed
        if abs(computed_gl - rec.reported_gain_loss) > GAIN_LOSS_TOLERANCE:
            findings.append(
                ValidationFinding(
                    rule_id="RULE-03-PROCEEDS-BASIS",
                    severity="ERROR",
                    field="reported_gain_loss",
                    message=(
                        f"Gain/loss mismatch: computed {computed_gl:.2f}, "
                        f"reported {rec.reported_gain_loss:.2f}."
                    ),
                    record_index=index,
                )
            )

    # RULE-04-COVERED-SECURITY
    if rec.is_covered_security:
        if rec.date_acquired is None:
            findings.append(
                ValidationFinding(
                    rule_id="RULE-04-COVERED-SECURITY",
                    severity="ERROR",
                    field="date_acquired",
                    message="Covered security requires Box 1d date_acquired.",
                    record_index=index,
                )
            )
        elif rec.date_acquired < COVERED_BASIS_EFFECTIVE_DATE:
            findings.append(
                ValidationFinding(
                    rule_id="RULE-04-COVERED-SECURITY",
                    severity="WARNING",
                    field="date_acquired",
                    message="Digital asset acquired before 2026-01-01 marked as covered security.",
                    record_index=index,
                )
            )
        if rec.cost_basis is None:
            findings.append(
                ValidationFinding(
                    rule_id="RULE-04-COVERED-SECURITY",
                    severity="ERROR",
                    field="cost_basis",
                    message="Covered security requires Box 1g cost_basis.",
                    record_index=index,
                )
            )
        if not rec.basis_reported_to_irs:
            findings.append(
                ValidationFinding(
                    rule_id="RULE-04-COVERED-SECURITY",
                    severity="ERROR",
                    field="basis_reported_to_irs",
                    message="Covered security must have basis_reported_to_irs=True.",
                    record_index=index,
                )
            )
    elif rec.basis_reported_to_irs:
        findings.append(
            ValidationFinding(
                rule_id="RULE-04-COVERED-SECURITY",
                severity="WARNING",
                field="basis_reported_to_irs",
                message="Non-covered security has basis_reported_to_irs=True.",
                record_index=index,
            )
        )

    # RULE-05-BACKUP-WITHHOLDING
    if rec.federal_tax_withheld < Decimal("0"):
        findings.append(
            ValidationFinding(
                rule_id="RULE-05-BACKUP-WITHHOLDING",
                severity="ERROR",
                field="federal_tax_withheld",
                message="Box 4 federal_tax_withheld cannot be negative.",
                record_index=index,
            )
        )
    elif rec.federal_tax_withheld > rec.gross_proceeds:
        findings.append(
            ValidationFinding(
                rule_id="RULE-05-BACKUP-WITHHOLDING",
                severity="ERROR",
                field="federal_tax_withheld",
                message="Box 4 federal_tax_withheld cannot exceed Box 1f gross_proceeds.",
                record_index=index,
            )
        )

    if rec.backup_withholding_required or rec.b_notice_active:
        expected_wh = (rec.gross_proceeds * BACKUP_WITHHOLDING_RATE).quantize(Decimal("0.01"))
        if abs(rec.federal_tax_withheld - expected_wh) > WITHHOLDING_TOLERANCE:
            findings.append(
                ValidationFinding(
                    rule_id="RULE-05-BACKUP-WITHHOLDING",
                    severity="ERROR",
                    field="federal_tax_withheld",
                    message=(
                        f"IRC 3406 backup withholding mismatch: expected {expected_wh:.2f} "
                        f"(24% of {rec.gross_proceeds:.2f}), got {rec.federal_tax_withheld:.2f}."
                    ),
                    record_index=index,
                )
            )

    return findings


def compute_canonical_receipt(
    transmission: IrisTransmission,
    findings: tuple[ValidationFinding, ...],
    valid: bool,
) -> str:
    """Compute deterministic canonical SHA-256 receipt over transmission and findings."""
    canonical_obj = {
        "engine_version": ENGINE_VERSION,
        "transmission_id": transmission.transmission_id,
        "tax_year": transmission.tax_year,
        "transmitter_tin": _strip_tin(transmission.transmitter_tin),
        "record_count": len(transmission.records),
        "valid": valid,
        "records": [
            {
                "record_id": r.record_id,
                "payer_tin": _strip_tin(r.payer_tin),
                "recipient_tin": _strip_tin(r.recipient_tin),
                "asset_code": r.asset_code.strip().upper(),
                "units": str(r.units.normalize()),
                "date_sold": r.date_sold.isoformat(),
                "gross_proceeds": f"{r.gross_proceeds:.2f}",
                "cost_basis": f"{r.cost_basis:.2f}" if r.cost_basis is not None else None,
                "federal_tax_withheld": f"{r.federal_tax_withheld:.2f}",
                "is_covered_security": r.is_covered_security,
            }
            for r in transmission.records
        ],
        "findings": [f.to_dict() for f in findings],
    }
    encoded = json.dumps(canonical_obj, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def verify_receipt(transmission: IrisTransmission, expected_sha256: str) -> bool:
    """Re-run deterministic validation and compare canonical SHA-256 receipt."""
    report = validate_transmission(transmission)
    return hmac.compare_digest(report.receipt_sha256, expected_sha256.strip().lower())


def validate_transmission(transmission: IrisTransmission) -> GateReport:
    """Execute all deterministic IRS IRIS Pub 5719 / Form 1099-DA gate rules."""
    findings: list[ValidationFinding] = []

    # Transmission-level checks (RULE-01 & RULE-06)
    if not (MIN_TAX_YEAR <= transmission.tax_year <= MAX_TAX_YEAR):
        findings.append(
            ValidationFinding(
                rule_id="RULE-06-IRIS-XML-SCHEMA",
                severity="ERROR",
                field="tax_year",
                message=f"TaxYear {transmission.tax_year} out of supported range 2025..2099.",
            )
        )

    tx_tin_ok, _, tx_tin_msg = validate_tin(transmission.transmitter_tin, "EIN")
    if not tx_tin_ok:
        findings.append(
            ValidationFinding(
                rule_id="RULE-01-TIN-EIN",
                severity="ERROR",
                field="transmitter_tin",
                message=f"Transmitter TIN invalid: {tx_tin_msg}",
            )
        )

    if not transmission.transmitter_name.strip():
        findings.append(
            ValidationFinding(
                rule_id="RULE-06-IRIS-XML-SCHEMA",
                severity="ERROR",
                field="transmitter_name",
                message="TransmitterName must not be empty.",
            )
        )

    if (
        transmission.declared_record_count is not None
        and transmission.declared_record_count != len(transmission.records)
    ):
        findings.append(
            ValidationFinding(
                rule_id="RULE-06-IRIS-XML-SCHEMA",
                severity="ERROR",
                field="declared_record_count",
                message=(
                    f"Declared TotalRecords ({transmission.declared_record_count}) "
                    f"does not match actual record count ({len(transmission.records)})."
                ),
            )
        )

    if not transmission.records:
        findings.append(
            ValidationFinding(
                rule_id="RULE-06-IRIS-XML-SCHEMA",
                severity="ERROR",
                field="records",
                message="Transmission must contain at least one Form 1099-DA record.",
            )
        )

    total_proceeds = Decimal("0")
    total_basis = Decimal("0")
    total_withheld = Decimal("0")

    for idx, rec in enumerate(transmission.records):
        findings.extend(_check_record_rules(rec, idx, transmission.tax_year))
        total_proceeds += rec.gross_proceeds
        if rec.cost_basis is not None:
            total_basis += rec.cost_basis
        total_withheld += rec.federal_tax_withheld

    findings_tuple = tuple(findings)
    error_count = sum(1 for f in findings_tuple if f.severity == "ERROR")
    warning_count = sum(1 for f in findings_tuple if f.severity == "WARNING")
    valid = error_count == 0
    receipt = compute_canonical_receipt(transmission, findings_tuple, valid)

    return GateReport(
        valid=valid,
        transmission_id=transmission.transmission_id,
        tax_year=transmission.tax_year,
        record_count=len(transmission.records),
        error_count=error_count,
        warning_count=warning_count,
        total_gross_proceeds=f"{total_proceeds:.2f}",
        total_cost_basis=f"{total_basis:.2f}",
        total_federal_tax_withheld=f"{total_withheld:.2f}",
        findings=findings_tuple,
        receipt_sha256=receipt,
        engine_version=ENGINE_VERSION,
    )


def _parse_tin_type(raw: str) -> TINType:
    val = raw.strip().upper()
    if val == "EIN":
        return "EIN"
    if val == "SSN":
        return "SSN"
    if val == "ITIN":
        return "ITIN"
    if val == "ATIN":
        return "ATIN"
    return "UNKNOWN"


def _parse_scheme(raw: str) -> AssetCodeScheme:
    val = raw.strip().upper()
    if val == "DTI":
        return "DTI"
    if val == "CUSIP":
        return "CUSIP"
    return "OTHER"


def _parse_holding_period(raw: str) -> HoldingPeriod:
    val = raw.strip().upper()
    if val == "SHORT":
        return "SHORT"
    if val == "LONG":
        return "LONG"
    return "UNKNOWN"


def _text(elem: ET.Element, tag: str, default: str = "") -> str:
    child = elem.find(tag)
    if child is None or child.text is None:
        return default
    return child.text.strip()


def _parse_bool(raw: str, default: bool = False) -> bool:
    val = raw.strip().lower()
    if val in {"true", "1", "yes", "y"}:
        return True
    if val in {"false", "0", "no", "n"}:
        return False
    return default


def _parse_decimal(raw: str, field_name: str) -> Decimal:
    try:
        return Decimal(raw.strip())
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Invalid decimal for {field_name}: {raw!r}") from exc


def _parse_date(raw: str, field_name: str) -> date:
    try:
        return date.fromisoformat(raw.strip())
    except ValueError as exc:
        raise ValueError(f"Invalid ISO date for {field_name}: {raw!r}") from exc


def parse_iris_xml(xml_text: str) -> IrisTransmission:
    """Safely parse an IRS IRIS Pub 5719 Form 1099-DA XML payload (XXE-protected)."""
    if _XXE_PATTERN.search(xml_text):
        raise ValueError("XML DOCTYPE/ENTITY declarations are forbidden (XXE protection).")

    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise ValueError(f"Malformed XML payload: {exc}") from exc

    # Strip namespace if present
    local_root = root.tag.split("}")[-1]
    if local_root != "IRTransmission":
        raise ValueError(f"Expected root <IRTransmission>, got <{local_root}>.")

    header = root.find("TransmissionHeader")
    if header is None:
        raise ValueError("Missing <TransmissionHeader> element.")

    transmission_id = _text(header, "TransmissionId", "TX-UNKNOWN")
    tax_year_raw = _text(header, "TaxYear")
    if not tax_year_raw.isdigit():
        raise ValueError(f"Invalid <TaxYear>: {tax_year_raw!r}")
    tax_year = int(tax_year_raw)
    transmitter_tin = _text(header, "TransmitterTIN")
    transmitter_name = _text(header, "TransmitterName")

    declared_raw = _text(header, "TotalRecords")
    declared_count: int | None = None
    if declared_raw:
        if not declared_raw.isdigit():
            raise ValueError(f"Invalid <TotalRecords>: {declared_raw!r}")
        declared_count = int(declared_raw)

    records: list[Form1099DARecord] = []
    for idx, node in enumerate(root.findall("Form1099DA")):
        rec_id = _text(node, "RecordId", f"REC-{idx + 1}")
        payer_tin = _text(node, "PayerTIN", transmitter_tin)
        payer_name = _text(node, "PayerName", transmitter_name)
        recipient_tin = _text(node, "RecipientTIN")
        tin_type = _parse_tin_type(_text(node, "RecipientTINType", "UNKNOWN"))
        recipient_name = _text(node, "RecipientName")
        rec_year_raw = _text(node, "TaxYear", str(tax_year))
        rec_year = int(rec_year_raw) if rec_year_raw.isdigit() else tax_year

        asset_code = _text(node, "Box1aAssetCode")
        scheme = _parse_scheme(_text(node, "Box1aScheme", "DTI"))
        asset_name = _text(node, "Box1bAssetName")

        units = _parse_decimal(_text(node, "Box1cUnits", "0"), "Box1cUnits")
        acq_raw = _text(node, "Box1dDateAcquired")
        date_acquired = _parse_date(acq_raw, "Box1dDateAcquired") if acq_raw else None
        sold_raw = _text(node, "Box1eDateSold")
        if not sold_raw:
            raise ValueError(f"Record {rec_id}: missing <Box1eDateSold>.")
        date_sold = _parse_date(sold_raw, "Box1eDateSold")

        gross_proceeds = _parse_decimal(
            _text(node, "Box1fGrossProceeds", "0"), "Box1fGrossProceeds"
        )
        basis_raw = _text(node, "Box1gCostBasis")
        cost_basis = _parse_decimal(basis_raw, "Box1gCostBasis") if basis_raw else None
        gl_raw = _text(node, "ReportedGainLoss")
        reported_gl = _parse_decimal(gl_raw, "ReportedGainLoss") if gl_raw else None

        amd = _parse_decimal(_text(node, "AccruedMarketDiscount", "0"), "AccruedMarketDiscount")
        wash = _parse_decimal(
            _text(node, "WashSaleLossDisallowed", "0"), "WashSaleLossDisallowed"
        )
        withheld = _parse_decimal(
            _text(node, "Box4FederalTaxWithheld", "0"), "Box4FederalTaxWithheld"
        )

        hp = _parse_holding_period(_text(node, "HoldingPeriod", "UNKNOWN"))

        records.append(
            Form1099DARecord(
                record_id=rec_id,
                payer_tin=payer_tin,
                payer_name=payer_name,
                recipient_tin=recipient_tin,
                recipient_tin_type=tin_type,
                recipient_name=recipient_name,
                tax_year=rec_year,
                asset_code=asset_code,
                asset_code_scheme=scheme,
                asset_name=asset_name,
                units=units,
                date_acquired=date_acquired,
                date_sold=date_sold,
                gross_proceeds=gross_proceeds,
                cost_basis=cost_basis,
                reported_gain_loss=reported_gl,
                accrued_market_discount=amd,
                wash_sale_loss_disallowed=wash,
                federal_tax_withheld=withheld,
                is_covered_security=_parse_bool(_text(node, "IsCoveredSecurity")),
                basis_reported_to_irs=_parse_bool(_text(node, "BasisReportedToIRS")),
                holding_period=hp,
                backup_withholding_required=_parse_bool(
                    _text(node, "BackupWithholdingRequired")
                ),
                b_notice_active=_parse_bool(_text(node, "BNoticeActive")),
                is_qualifying_stablecoin=_parse_bool(_text(node, "IsQualifyingStablecoin")),
                is_specified_nft=_parse_bool(_text(node, "IsSpecifiedNFT")),
            )
        )

    return IrisTransmission(
        transmission_id=transmission_id,
        tax_year=tax_year,
        transmitter_tin=transmitter_tin,
        transmitter_name=transmitter_name,
        declared_record_count=declared_count,
        records=tuple(records),
    )


def parse_iris_json(data: dict[str, Any]) -> IrisTransmission:
    """Parse a JSON dictionary into an IrisTransmission."""
    tx_id = str(data.get("transmission_id", "TX-JSON"))
    tax_year = int(data["tax_year"])
    tx_tin = str(data.get("transmitter_tin", ""))
    tx_name = str(data.get("transmitter_name", ""))
    declared = data.get("declared_record_count")
    declared_count = int(declared) if declared is not None else None

    records: list[Form1099DARecord] = []
    for idx, item in enumerate(data.get("records", [])):
        acq = item.get("date_acquired")
        basis = item.get("cost_basis")
        gl = item.get("reported_gain_loss")
        tin_type = _parse_tin_type(str(item.get("recipient_tin_type", "UNKNOWN")))
        scheme = _parse_scheme(str(item.get("asset_code_scheme", "DTI")))
        hp = _parse_holding_period(str(item.get("holding_period", "UNKNOWN")))

        records.append(
            Form1099DARecord(
                record_id=str(item.get("record_id", f"REC-{idx + 1}")),
                payer_tin=str(item.get("payer_tin", tx_tin)),
                payer_name=str(item.get("payer_name", tx_name)),
                recipient_tin=str(item.get("recipient_tin", "")),
                recipient_tin_type=tin_type,
                recipient_name=str(item.get("recipient_name", "")),
                tax_year=int(item.get("tax_year", tax_year)),
                asset_code=str(item.get("asset_code", "")),
                asset_code_scheme=scheme,
                asset_name=str(item.get("asset_name", "")),
                units=_parse_decimal(str(item["units"]), "units"),
                date_acquired=_parse_date(str(acq), "date_acquired") if acq else None,
                date_sold=_parse_date(str(item["date_sold"]), "date_sold"),
                gross_proceeds=_parse_decimal(str(item["gross_proceeds"]), "gross_proceeds"),
                cost_basis=_parse_decimal(str(basis), "cost_basis") if basis is not None else None,
                reported_gain_loss=(
                    _parse_decimal(str(gl), "reported_gain_loss") if gl is not None else None
                ),
                accrued_market_discount=_parse_decimal(
                    str(item.get("accrued_market_discount", "0")), "accrued_market_discount"
                ),
                wash_sale_loss_disallowed=_parse_decimal(
                    str(item.get("wash_sale_loss_disallowed", "0")), "wash_sale_loss_disallowed"
                ),
                federal_tax_withheld=_parse_decimal(
                    str(item.get("federal_tax_withheld", "0")), "federal_tax_withheld"
                ),
                is_covered_security=bool(item.get("is_covered_security", False)),
                basis_reported_to_irs=bool(item.get("basis_reported_to_irs", False)),
                holding_period=hp,
                backup_withholding_required=bool(item.get("backup_withholding_required", False)),
                b_notice_active=bool(item.get("b_notice_active", False)),
                is_qualifying_stablecoin=bool(item.get("is_qualifying_stablecoin", False)),
                is_specified_nft=bool(item.get("is_specified_nft", False)),
            )
        )

    return IrisTransmission(
        transmission_id=tx_id,
        tax_year=tax_year,
        transmitter_tin=tx_tin,
        transmitter_name=tx_name,
        declared_record_count=declared_count,
        records=tuple(records),
    )

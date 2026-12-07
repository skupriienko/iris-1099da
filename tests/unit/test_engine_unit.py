"""Unit tests for IRS IRIS Pub 5719 / Form 1099-DA deterministic rules."""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from irs_iris_1099da_gate.engine import (
    compute_cusip_check_digit,
    compute_dti_check_char,
    parse_iris_xml,
    validate_cusip,
    validate_dti,
    validate_tin,
    validate_transmission,
    verify_receipt,
)
from irs_iris_1099da_gate.license_guard import LicenseError, check_license, require_license
from irs_iris_1099da_gate.models import Form1099DARecord, IrisTransmission


def _valid_dti() -> str:
    return "4H95J0R2" + compute_dti_check_char("4H95J0R2")


def _sample_record(**overrides: object) -> Form1099DARecord:
    base = Form1099DARecord(
        record_id="REC-001",
        payer_tin="12-3456789",
        payer_name="Acme Digital Broker LLC",
        recipient_tin="123-45-6789",
        recipient_tin_type="SSN",
        recipient_name="Jane Doe",
        tax_year=2026,
        asset_code=_valid_dti(),
        asset_code_scheme="DTI",
        asset_name="Bitcoin",
        units=Decimal("0.5"),
        date_acquired=date(2026, 1, 15),
        date_sold=date(2026, 6, 15),
        gross_proceeds=Decimal("50000.00"),
        cost_basis=Decimal("40000.00"),
        reported_gain_loss=Decimal("10000.00"),
        federal_tax_withheld=Decimal("0.00"),
        is_covered_security=True,
        basis_reported_to_irs=True,
        holding_period="SHORT",
    )
    if not overrides:
        return base
    return replace(base, **overrides)  # type: ignore[arg-type]


def test_tin_ein_ssn_itin_validation() -> None:
    assert validate_tin("12-3456789", "EIN")[0] is True
    assert validate_tin("00-1234567", "EIN")[0] is False
    assert validate_tin("99-9999999", "EIN")[0] is False
    assert validate_tin("123-45-6789", "SSN")[0] is True
    assert validate_tin("666-12-3456", "SSN")[0] is False
    assert validate_tin("912-70-1234", "ITIN")[0] is True
    assert validate_tin("912-00-1234", "ITIN")[0] is False


def test_dti_and_cusip_check_digits() -> None:
    dti = _valid_dti()
    assert validate_dti(dti)[0] is True
    bad_dti = dti[:-1] + ("0" if dti[-1] != "0" else "1")
    assert validate_dti(bad_dti)[0] is False

    # Real-world CUSIPs: Apple (037833100), Microsoft (594918104)
    assert compute_cusip_check_digit("03783310") == "0"
    assert validate_cusip("037833100")[0] is True
    assert validate_cusip("594918104")[0] is True
    assert validate_cusip("037833101")[0] is False


def test_covered_security_and_gain_loss_reconciliation() -> None:
    rec = _sample_record()
    tx = IrisTransmission(
        transmission_id="TX-2026-001",
        tax_year=2026,
        transmitter_tin="12-3456789",
        transmitter_name="Acme Digital Broker LLC",
        declared_record_count=1,
        records=(rec,),
    )
    report = validate_transmission(tx)
    assert report.valid is True
    assert report.error_count == 0
    assert verify_receipt(tx, report.receipt_sha256) is True

    # Covered security missing cost basis fails RULE-04
    bad_rec = _sample_record(cost_basis=None, reported_gain_loss=None)
    bad_tx = IrisTransmission(
        transmission_id="TX-2026-002",
        tax_year=2026,
        transmitter_tin="12-3456789",
        transmitter_name="Acme Digital Broker LLC",
        declared_record_count=1,
        records=(bad_rec,),
    )
    bad_report = validate_transmission(bad_tx)
    assert bad_report.valid is False
    assert any(f.rule_id == "RULE-04-COVERED-SECURITY" for f in bad_report.findings)


def test_backup_withholding_24_percent_rule() -> None:
    rec_ok = _sample_record(
        gross_proceeds=Decimal("1000.00"),
        cost_basis=Decimal("800.00"),
        reported_gain_loss=Decimal("200.00"),
        federal_tax_withheld=Decimal("240.00"),
        backup_withholding_required=True,
    )
    tx_ok = IrisTransmission("TX-WH-1", 2026, "12-3456789", "Acme", 1, (rec_ok,))
    assert validate_transmission(tx_ok).valid is True

    rec_bad = _sample_record(
        gross_proceeds=Decimal("1000.00"),
        cost_basis=Decimal("800.00"),
        reported_gain_loss=Decimal("200.00"),
        federal_tax_withheld=Decimal("100.00"),
        backup_withholding_required=True,
    )
    tx_bad = IrisTransmission("TX-WH-2", 2026, "12-3456789", "Acme", 1, (rec_bad,))
    rep_bad = validate_transmission(tx_bad)
    assert rep_bad.valid is False
    assert any(f.rule_id == "RULE-05-BACKUP-WITHHOLDING" for f in rep_bad.findings)


def test_xxe_rejected_in_xml_parser() -> None:
    xxe_xml = (
        '<?xml version="1.0"?>'
        '<!DOCTYPE foo [<!ENTITY xxe SYSTEM "file:///etc/passwd">]>'
        "<IRTransmission><TransmissionHeader/></IRTransmission>"
    )
    with pytest.raises(ValueError, match="XXE"):
        parse_iris_xml(xxe_xml)


def test_license_guard_community_and_enforced(tmp_path: Path) -> None:
    assert check_license(enforce=False).authorized is True
    missing_key = tmp_path / "missing"
    assert check_license(enforce=True, license_key="bad", key_path=missing_key).authorized is False
    with pytest.raises(LicenseError):
        require_license(enforce=True, license_key="bad", key_path=tmp_path / "missing")

    key_file = tmp_path / "license.key"
    key_file.write_text("irs_1099da_live_test_token_123456", encoding="utf-8")
    status = require_license(enforce=True, key_path=key_file)
    assert status.authorized is True
    assert status.tier == "enterprise"

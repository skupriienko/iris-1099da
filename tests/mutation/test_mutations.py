"""Mutation-style tests verifying single-character/field perturbations are caught."""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from decimal import Decimal

from irs_iris_1099da_gate.engine import (
    DTI_ALPHABET,
    compute_dti_check_char,
    validate_cusip,
    validate_dti,
    validate_transmission,
)
from irs_iris_1099da_gate.models import Form1099DARecord, IrisTransmission


def test_mutation_single_char_dti_always_detected() -> None:
    body8 = "4H95J0R2"
    valid = body8 + compute_dti_check_char(body8)
    for pos in range(len(valid)):
        orig = valid[pos]
        alt = next(ch for ch in DTI_ALPHABET if ch != orig)
        mutated = valid[:pos] + alt + valid[pos + 1 :]
        assert validate_dti(mutated)[0] is False


def test_mutation_single_digit_cusip_always_detected() -> None:
    valid = "037833100"
    for pos in range(len(valid)):
        orig = valid[pos]
        alt = "1" if orig != "1" else "2"
        mutated = valid[:pos] + alt + valid[pos + 1 :]
        assert validate_cusip(mutated)[0] is False


def test_mutation_receipt_changes_on_one_cent_proceeds_delta() -> None:
    dti = "4H95J0R2" + compute_dti_check_char("4H95J0R2")
    base = Form1099DARecord(
        record_id="MUT-1",
        payer_tin="12-3456789",
        payer_name="Broker",
        recipient_tin="123-45-6789",
        recipient_tin_type="SSN",
        recipient_name="Taxpayer",
        tax_year=2026,
        asset_code=dti,
        asset_code_scheme="DTI",
        asset_name="BTC",
        units=Decimal("1"),
        date_acquired=date(2026, 1, 10),
        date_sold=date(2026, 5, 10),
        gross_proceeds=Decimal("10000.00"),
        cost_basis=Decimal("8000.00"),
        is_covered_security=True,
        basis_reported_to_irs=True,
    )
    mutated = replace(base, gross_proceeds=Decimal("10000.01"))
    r1 = validate_transmission(IrisTransmission("TX-M", 2026, "12-3456789", "Broker", 1, (base,)))
    r2 = validate_transmission(
        IrisTransmission("TX-M", 2026, "12-3456789", "Broker", 1, (mutated,))
    )
    assert r1.receipt_sha256 != r2.receipt_sha256

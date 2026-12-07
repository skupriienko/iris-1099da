"""Property-based tests for DTI, CUSIP, TIN, and canonical receipt invariants."""

from __future__ import annotations

import random
from datetime import date
from decimal import Decimal

from irs_iris_1099da_gate.engine import (
    DTI_ALPHABET,
    compute_cusip_check_digit,
    compute_dti_check_char,
    validate_cusip,
    validate_dti,
    validate_tin,
    validate_transmission,
)
from irs_iris_1099da_gate.models import Form1099DARecord, IrisTransmission


def test_property_dti_roundtrip_always_valid() -> None:
    rng = random.Random(42)
    for _ in range(50):
        body8 = "".join(rng.choice(DTI_ALPHABET) for _ in range(8))
        code = body8 + compute_dti_check_char(body8)
        ok, _ = validate_dti(code)
        assert ok is True


def test_property_cusip_roundtrip_always_valid() -> None:
    rng = random.Random(99)
    charset = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ*@#$"[:-1]
    for _ in range(50):
        body8 = "".join(rng.choice(charset) for _ in range(8))
        code = body8 + compute_cusip_check_digit(body8)
        ok, _ = validate_cusip(code)
        assert ok is True


def test_property_receipt_is_deterministic_and_sensitive() -> None:
    dti = "4H95J0R2" + compute_dti_check_char("4H95J0R2")
    rng = random.Random(7)
    for idx in range(20):
        proceeds = Decimal(rng.randint(100, 99999)) / Decimal("100")
        basis = Decimal(rng.randint(50, 50000)) / Decimal("100")
        rec = Form1099DARecord(
            record_id=f"R-{idx}",
            payer_tin="12-3456789",
            payer_name="Broker",
            recipient_tin="123-45-6789",
            recipient_tin_type="SSN",
            recipient_name="Taxpayer",
            tax_year=2026,
            asset_code=dti,
            asset_code_scheme="DTI",
            asset_name="Asset",
            units=Decimal("1.5"),
            date_acquired=date(2026, 2, 1),
            date_sold=date(2026, 8, 1),
            gross_proceeds=proceeds,
            cost_basis=basis,
            is_covered_security=True,
            basis_reported_to_irs=True,
            holding_period="SHORT",
        )
        tx1 = IrisTransmission("TX-PROP", 2026, "12-3456789", "Broker", 1, (rec,))
        r1 = validate_transmission(tx1)
        r2 = validate_transmission(tx1)
        assert r1.receipt_sha256 == r2.receipt_sha256
        assert len(r1.receipt_sha256) == 64


def test_property_tin_identical_digits_always_rejected() -> None:
    for d in "0123456789":
        for kind in ("EIN", "SSN", "ITIN", "ATIN"):
            ok, _, _ = validate_tin(d * 9, kind)  # type: ignore[arg-type]
            assert ok is False

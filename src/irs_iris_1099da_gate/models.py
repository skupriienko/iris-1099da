"""Typed domain models for IRS IRIS Pub 5719 / Form 1099-DA validation."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any, Literal

Severity = Literal["ERROR", "WARNING", "INFO"]
TINType = Literal["EIN", "SSN", "ITIN", "ATIN", "UNKNOWN"]
AssetCodeScheme = Literal["DTI", "CUSIP", "OTHER"]
HoldingPeriod = Literal["SHORT", "LONG", "UNKNOWN"]


@dataclass(frozen=True, slots=True)
class ValidationFinding:
    """Single deterministic rule finding for a Form 1099-DA transmission or record."""

    rule_id: str
    severity: Severity
    field: str
    message: str
    record_index: int | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize finding to a JSON-compatible dictionary."""
        return {
            "rule_id": self.rule_id,
            "severity": self.severity,
            "field": self.field,
            "message": self.message,
            "record_index": self.record_index,
        }


@dataclass(frozen=True, slots=True)
class Form1099DARecord:
    """Normalized IRS Form 1099-DA (Digital Asset Proceeds) record."""

    record_id: str
    payer_tin: str
    payer_name: str
    recipient_tin: str
    recipient_tin_type: TINType
    recipient_name: str
    tax_year: int
    asset_code: str
    asset_code_scheme: AssetCodeScheme
    asset_name: str
    units: Decimal
    date_acquired: date | None
    date_sold: date
    gross_proceeds: Decimal
    cost_basis: Decimal | None
    reported_gain_loss: Decimal | None = None
    accrued_market_discount: Decimal = Decimal("0")
    wash_sale_loss_disallowed: Decimal = Decimal("0")
    federal_tax_withheld: Decimal = Decimal("0")
    is_covered_security: bool = False
    basis_reported_to_irs: bool = False
    holding_period: HoldingPeriod = "UNKNOWN"
    backup_withholding_required: bool = False
    b_notice_active: bool = False
    is_qualifying_stablecoin: bool = False
    is_specified_nft: bool = False


@dataclass(frozen=True, slots=True)
class IrisTransmission:
    """IRS IRIS Pub 5719 Form 1099-DA transmission envelope."""

    transmission_id: str
    tax_year: int
    transmitter_tin: str
    transmitter_name: str
    declared_record_count: int | None
    records: tuple[Form1099DARecord, ...]


@dataclass(frozen=True, slots=True)
class GateReport:
    """Complete pre-flight reconciliation report with canonical SHA-256 receipt."""

    valid: bool
    transmission_id: str
    tax_year: int
    record_count: int
    error_count: int
    warning_count: int
    total_gross_proceeds: str
    total_cost_basis: str
    total_federal_tax_withheld: str
    findings: tuple[ValidationFinding, ...]
    receipt_sha256: str
    engine_version: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize report to a JSON-compatible dictionary."""
        return {
            "valid": self.valid,
            "transmission_id": self.transmission_id,
            "tax_year": self.tax_year,
            "record_count": self.record_count,
            "error_count": self.error_count,
            "warning_count": self.warning_count,
            "total_gross_proceeds": self.total_gross_proceeds,
            "total_cost_basis": self.total_cost_basis,
            "total_federal_tax_withheld": self.total_federal_tax_withheld,
            "findings": [f.to_dict() for f in self.findings],
            "receipt_sha256": self.receipt_sha256,
            "engine_version": self.engine_version,
        }

"""IRS IRIS Pub 5719 / Form 1099-DA Digital Asset Broker Reconciliation Gate."""

from irs_iris_1099da_gate.engine import (
    ENGINE_VERSION,
    compute_canonical_receipt,
    compute_cusip_check_digit,
    compute_dti_check_char,
    parse_iris_json,
    parse_iris_xml,
    validate_cusip,
    validate_dti,
    validate_tin,
    validate_transmission,
    verify_receipt,
)
from irs_iris_1099da_gate.license_guard import (
    LicenseError,
    LicenseStatus,
    check_license,
    require_license,
)
from irs_iris_1099da_gate.models import (
    AssetCodeScheme,
    Form1099DARecord,
    GateReport,
    HoldingPeriod,
    IrisTransmission,
    Severity,
    TINType,
    ValidationFinding,
)

__all__ = [
    "ENGINE_VERSION",
    "AssetCodeScheme",
    "Form1099DARecord",
    "GateReport",
    "HoldingPeriod",
    "IrisTransmission",
    "LicenseError",
    "LicenseStatus",
    "Severity",
    "TINType",
    "ValidationFinding",
    "check_license",
    "compute_canonical_receipt",
    "compute_cusip_check_digit",
    "compute_dti_check_char",
    "parse_iris_json",
    "parse_iris_xml",
    "require_license",
    "validate_cusip",
    "validate_dti",
    "validate_tin",
    "validate_transmission",
    "verify_receipt",
]

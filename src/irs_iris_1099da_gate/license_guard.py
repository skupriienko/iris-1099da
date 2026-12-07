"""Zero-dependency commercial license guard for irs-iris-1099da-gate."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

LICENSE_PREFIX = "irs_1099da_live_"
MIN_KEY_LENGTH = 24


class LicenseError(PermissionError):
    """Raised when commercial enforcement is active and no valid license is found."""


@dataclass(frozen=True, slots=True)
class LicenseStatus:
    """Result of evaluating the active license contour."""

    enforced: bool
    authorized: bool
    tier: str
    reason: str


def default_license_path() -> Path:
    """Return default user-scoped license key path under Path.home()."""
    return Path.home() / ".irs-iris-1099da-gate" / "license.key"


def is_valid_license_format(token: str) -> bool:
    """Validate structural format of a commercial license token."""
    cleaned = token.strip()
    if len(cleaned) < MIN_KEY_LENGTH:
        return False
    if not cleaned.startswith(LICENSE_PREFIX):
        return False
    suffix = cleaned[len(LICENSE_PREFIX) :]
    return suffix.replace("_", "").replace("-", "").isalnum()


def check_license(
    *,
    license_key: str | None = None,
    enforce: bool | None = None,
    key_path: Path | None = None,
) -> LicenseStatus:
    """Evaluate license enforcement state without network calls."""
    if enforce is None:
        enforce = os.environ.get("IRS_1099DA_ENFORCE_LICENSE", "0") == "1"

    if not enforce:
        return LicenseStatus(
            enforced=False,
            authorized=True,
            tier="community-seed",
            reason="License enforcement disabled (Community Seed / Apache-2.0 core).",
        )

    candidate = license_key or os.environ.get("IRS_1099DA_LICENSE_KEY", "")
    if not candidate:
        resolved_path = key_path or default_license_path()
        if resolved_path.is_file():
            candidate = resolved_path.read_text(encoding="utf-8").strip()

    if is_valid_license_format(candidate):
        return LicenseStatus(
            enforced=True,
            authorized=True,
            tier="enterprise",
            reason="Valid commercial enterprise license token.",
        )

    return LicenseStatus(
        enforced=True,
        authorized=False,
        tier="unlicensed",
        reason="Missing or invalid IRS_1099DA_LICENSE_KEY while enforcement is enabled.",
    )


def require_license(
    *,
    license_key: str | None = None,
    enforce: bool | None = None,
    key_path: Path | None = None,
) -> LicenseStatus:
    """Ensure commercial license is valid when enforcement is enabled."""
    status = check_license(license_key=license_key, enforce=enforce, key_path=key_path)
    if not status.authorized:
        raise LicenseError(status.reason)
    return status

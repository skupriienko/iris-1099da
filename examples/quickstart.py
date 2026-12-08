"""Quickstart example for iris-1099da."""

from iris_1099da import validate_cusip, validate_tin


def main() -> None:
    tin_ok, tin_kind, _ = validate_tin("12-3456789", kind="EIN")
    cusip_ok, _ = validate_cusip("037833100")
    print(f"EIN valid: {tin_ok} ({tin_kind}) | CUSIP valid: {cusip_ok}")


if __name__ == "__main__":
    main()

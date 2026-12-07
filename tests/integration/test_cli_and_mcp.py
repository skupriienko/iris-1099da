"""End-to-end integration tests for CLI and MCP 2026-07-28 stdio server."""

from __future__ import annotations

import io
import json
from pathlib import Path

from irs_iris_1099da_gate.cli import main as cli_main
from irs_iris_1099da_gate.engine import compute_dti_check_char
from irs_iris_1099da_gate.mcp_server import MCP_PROTOCOL_VERSION, serve_stdio


def _sample_xml() -> str:
    dti = "4H95J0R2" + compute_dti_check_char("4H95J0R2")
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<IRTransmission>
  <TransmissionHeader>
    <TransmissionId>TX-INT-2026</TransmissionId>
    <TaxYear>2026</TaxYear>
    <TransmitterTIN>12-3456789</TransmitterTIN>
    <TransmitterName>Acme Digital Broker</TransmitterName>
    <TotalRecords>1</TotalRecords>
  </TransmissionHeader>
  <Form1099DA>
    <RecordId>REC-1</RecordId>
    <PayerTIN>12-3456789</PayerTIN>
    <PayerName>Acme Digital Broker</PayerName>
    <RecipientTIN>123-45-6789</RecipientTIN>
    <RecipientTINType>SSN</RecipientTINType>
    <RecipientName>Alice Smith</RecipientName>
    <TaxYear>2026</TaxYear>
    <Box1aAssetCode>{dti}</Box1aAssetCode>
    <Box1aScheme>DTI</Box1aScheme>
    <Box1bAssetName>Bitcoin</Box1bAssetName>
    <Box1cUnits>0.25</Box1cUnits>
    <Box1dDateAcquired>2026-01-10</Box1dDateAcquired>
    <Box1eDateSold>2026-07-20</Box1eDateSold>
    <Box1fGrossProceeds>25000.00</Box1fGrossProceeds>
    <Box1gCostBasis>20000.00</Box1gCostBasis>
    <ReportedGainLoss>5000.00</ReportedGainLoss>
    <Box4FederalTaxWithheld>0.00</Box4FederalTaxWithheld>
    <IsCoveredSecurity>true</IsCoveredSecurity>
    <BasisReportedToIRS>true</BasisReportedToIRS>
    <HoldingPeriod>SHORT</HoldingPeriod>
  </Form1099DA>
</IRTransmission>
"""


def test_integration_cli_validate_and_verify_receipt(tmp_path: Path, capsys: object) -> None:
    xml_file = tmp_path / "filing.xml"
    xml_file.write_text(_sample_xml(), encoding="utf-8")

    rc = cli_main(["validate", str(xml_file)])
    assert rc == 0
    captured = capsys.readouterr()  # type: ignore[attr-defined]
    report = json.loads(captured.out)
    assert report["valid"] is True
    receipt = report["receipt_sha256"]

    rc_verify = cli_main(["verify-receipt", str(xml_file), receipt])
    assert rc_verify == 0


def test_integration_mcp_stdio_protocol_2026_07_28() -> None:
    xml_payload = _sample_xml()
    requests = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "ping"},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/list"},
        {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {
                "name": "validate_1099da_transmission",
                "arguments": {"payload": xml_payload, "format": "xml"},
            },
        },
        {
            "jsonrpc": "2.0",
            "id": 5,
            "method": "tools/call",
            "params": {
                "name": "reconcile_backup_withholding",
                "arguments": {
                    "gross_proceeds": "1000.00",
                    "federal_tax_withheld": "240.00",
                    "backup_withholding_required": True,
                },
            },
        },
    ]
    raw_in = "\n".join(json.dumps(r) for r in requests) + "\n"
    in_buf = io.BytesIO(raw_in.encode("utf-8"))
    out_buf = io.BytesIO()
    assert serve_stdio(stdin=in_buf, stdout=out_buf) == 0

    lines = [json.loads(line) for line in out_buf.getvalue().decode("utf-8").splitlines() if line]
    assert len(lines) == 5  # notification produces no response
    assert lines[0]["result"]["protocolVersion"] == MCP_PROTOCOL_VERSION
    assert lines[1]["result"] == {}
    assert len(lines[2]["result"]["tools"]) >= 4

    val_result = json.loads(lines[3]["result"]["content"][0]["text"])
    assert val_result["valid"] is True

    wh_result = json.loads(lines[4]["result"]["content"][0]["text"])
    assert wh_result["valid"] is True

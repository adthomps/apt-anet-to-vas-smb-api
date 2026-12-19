"""Partner detection ignores scoring files and negated mentions.

Stdlib unittest. No network, no secrets.
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from anet_vas_smb_mcp.tools import InventoryToolHandler  # noqa: E402
from anet_vas_smb_mcp.tools.inventory_tools import (  # noqa: E402
    _collect_facts,
    _open_questions,
    partner_decision,
)
from anet_vas_smb_mcp.utils.workstreams import workstream_ids  # noqa: E402

CORPUS = ROOT / "tests" / "eval" / "corpus"
SIM_PAGE = {
    "path": "public/index.html",
    "excerpt": (
        "SIM hosted form. fingerprint x_fp_hash x_fp_sequence x_fp_timestamp "
        "x_login. Form posts to https://test.authorize.net/gateway/transact.dll"
    ),
}
SIM_SERVER = {
    "path": "src/index.js",
    "excerpt": "signs x_fp_hash with ANET_SIGNATURE_KEY and posts the SIM form",
}
# Same text as the Harbor and Co. sample scoring file. The not_present list names ISV.
SAMPLE_EXPECTED_FINDINGS = """{
  "$comment": "Expected findings for the ANET to VAS SMB MCP scanner. Scored by the MCP's sample test. Product names use the MCP vocabulary.",
  "sample": "sim-sandbox-demo",
  "merchant": "Harbor and Co.",
  "expected": {
    "product": "SIM",
    "companions": [],
    "integration": "Server signs x_fp_hash (HMAC-SHA512 Signature Key); browser posts to the hosted payment form",
    "fields": [
      "x_fp_hash",
      "x_show_form",
      "x_line_item",
      "x_receipt_link_url"
    ],
    "anet_refund_note": true,
    "not_present": [
      "CIM",
      "ARB",
      "Silent Post",
      "Relay Response",
      "ISV plugin"
    ]
  }
}
"""


def _corpus_files(case: str) -> list[dict[str, str]]:
    src = CORPUS / case / "src"
    rows = []
    for path in sorted(src.rglob("*")):
        if path.is_file():
            rows.append({"path": path.relative_to(src).as_posix(), "excerpt": path.read_text(encoding="utf-8")})
    return rows


def inventory(files: list[dict[str, str]]) -> str:
    return InventoryToolHandler().inventory_anet_integration(json.dumps(files))


class PartnerDetectionTests(unittest.TestCase):
    def test_sample_expected_findings_does_not_claim_partner(self) -> None:
        files = [
            SIM_PAGE,
            SIM_SERVER,
            {"path": "expected-findings.json", "excerpt": SAMPLE_EXPECTED_FINDINGS},
        ]
        facts = _collect_facts(files)
        self.assertFalse(facts["partner_shown"])
        self.assertEqual(partner_decision(facts, {}), "")
        out = inventory(files)
        self.assertIn("The excerpts do not show a partner or technology-partner integration.", out)
        self.assertNotIn("The excerpts show a partner or technology-partner integration.", out)
        self.assertNotIn("clientReferenceInformation.partner.solutionId` stays a placeholder", out)
        self.assertIn("`partner_integration`:", out)
        self.assertIn("Ask whether this is a partner integration", out)
        question_ids = {item["id"] for item in _open_questions("SIM", facts, {})}
        self.assertIn("partner_integration", question_ids)
        self.assertNotIn("partner_onboarding", workstream_ids("SIM", facts, [], {}))
        plan = InventoryToolHandler().draft_migration_plan(files=json.dumps(files))
        self.assertNotIn("Partner and multi-merchant onboarding", plan)
        self.assertNotIn("partner: { solutionId:", plan)

    def test_isv_fixture_still_claims_partner(self) -> None:
        files = _corpus_files("isv-multitenant-saas")
        blob = "\n".join(item["excerpt"] for item in files)
        self.assertIn("SOLUTION_ID", blob)
        self.assertIn("solution.id", blob)
        facts = _collect_facts(files)
        self.assertTrue(facts["partner_shown"])
        self.assertEqual(partner_decision(facts, {}), "yes")
        out = inventory(files)
        self.assertIn("The excerpts show a partner or technology-partner integration.", out)
        self.assertIn("clientReferenceInformation.partner.solutionId` stays a placeholder", out)
        self.assertNotIn("`partner_integration`:", out)

    def test_merchant_json_solution_id_is_still_detected(self) -> None:
        files = [
            SIM_PAGE,
            SIM_SERVER,
            {
                "path": "config/partner.json",
                "excerpt": '{"clientReferenceInformation": {"partner": {"solutionId": "MERCHANT_VALUE"}}}',
            },
        ]
        facts = _collect_facts(files)
        self.assertTrue(facts["partner_shown"])
        out = inventory(files)
        self.assertIn("The excerpts show a partner or technology-partner integration.", out)
        self.assertNotIn("`partner_integration`:", out)

    def test_negated_isv_mention_is_not_a_partner(self) -> None:
        files = [
            SIM_PAGE,
            {
                "path": "src/index.js",
                "excerpt": "signs x_fp_hash. This checkout has no ISV plugin and ISV plugin is not present.",
            },
        ]
        facts = _collect_facts(files)
        self.assertFalse(facts["partner_shown"])
        out = inventory(files)
        self.assertIn("The excerpts do not show a partner or technology-partner integration.", out)
        self.assertIn("`partner_integration`:", out)
        self.assertNotIn("clientReferenceInformation.partner.solutionId` stays a placeholder", out)


if __name__ == "__main__":
    unittest.main()

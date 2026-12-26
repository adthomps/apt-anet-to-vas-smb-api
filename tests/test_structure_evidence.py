"""Slice 6 evidence: UC-first contract, inventory fixtures, and chat-failure negatives.

Stdlib unittest. No network, no secrets. Green harness is not sample-demo or Sandbox proof.
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
FIXTURES = ROOT / "tests" / "fixtures" / "inventory_consistency"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from anet_vas_smb_mcp.tools import (  # noqa: E402
    CoverageToolHandler,
    InventoryToolHandler,
    MigrationToolHandler,
    MoveToolHandler,
)
from anet_vas_smb_mcp.tools.move_tools import package_fit, suggest_enhancement_rows  # noqa: E402
from anet_vas_smb_mcp.utils.catalog import (  # noqa: E402
    load_api_catalog,
    load_catalog_endpoints,
    load_guidance_catalog,
    load_move_catalog,
)
from anet_vas_smb_mcp.utils.destination import (  # noqa: E402
    UC_ID,
    destination_conflict,
    destination_id,
    destination_surfaces,
)
from anet_vas_smb_mcp.utils.skill_files import read_skill_text  # noqa: E402

READY_ANSWERS = {
    "country": "US",
    "locale": "en_US",
    "origin": "https://checkout.example",
    "receipt_url": "https://checkout.example/receipt",
    "cancel_url": "https://checkout.example/cancel",
    "checkout_layout": "embedded",
    "add_payment_types": "no",
    "allowedPaymentTypes": ["PANENTRY"],
    "save_credentials": "no",
    "payer_auth": "no",
    "fulfillment_needs_webhook": "wait",
    "send_receipt_email": "no",
    "language": "javascript",
    "partner_integration": "no",
    "secret_store": "process environment variables",
    "environment": "sandbox",
    "jwt_form": "shared_secret",
}


def fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


class StructureEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        load_api_catalog.cache_clear()
        load_guidance_catalog.cache_clear()
        load_move_catalog.cache_clear()
        load_catalog_endpoints.cache_clear()
        cls.inventory = InventoryToolHandler()
        cls.migration = MigrationToolHandler()
        cls.coverage = CoverageToolHandler()
        cls.move = MoveToolHandler()
        cls.dpm_thin = fixture("dpm_card_inputs.json")
        cls.dpm_carried = fixture("dpm_carried.json")
        cls.sim = fixture("sim_no_card_inputs.json")

    def test_cross_tool_uc_first_contract_for_dpm(self) -> None:
        self.assertEqual(destination_id("DPM"), UC_ID)
        self.assertEqual(destination_conflict("DPM"), [])
        self.assertEqual(set(destination_surfaces("DPM").values()), {UC_ID})

        skill = read_skill_text()
        hosted = read_skill_text("references/hosted-checkout.md")
        blob = f"{skill}\n{hosted}".lower()
        self.assertIn("unified checkout", blob)
        self.assertIn("flex only when unified checkout cannot", blob)
        self.assertIn("dpm", blob)

        mapped = self.migration.map_anet_concept("DPM")
        self.assertIn("Destination id: `unified_checkout`", mapped)
        self.assertIn("→ Unified Checkout", mapped)
        self.assertNotIn("→ Unified Checkout or Flex", mapped)

        field_map = self.coverage.get_field_map("DPM")
        self.assertIn("Destination id: `unified_checkout`", field_map)
        self.assertIn("POST /uc/v1/sessions", field_map)
        self.assertNotIn("POST /microform/v2/sessions", field_map)

        catalog = self.coverage.get_catalog_endpoint("uc_session")
        self.assertIn("Unified Checkout", catalog)
        self.assertIn("`/uc/v1/sessions`", catalog)
        self.assertIn("Flex stays the fallback only when Unified Checkout cannot", catalog)

        fit = load_move_catalog()["vas_smb_package"]["product_fit"]["DPM"]
        self.assertEqual(fit, ["unified_checkout"])
        rows = {row["item"]: row["capabilities"] for row in package_fit("DPM", [])}
        self.assertEqual(rows["DPM"], ["Unified Checkout"])

        inventory = self.inventory.inventory_anet_integration(self.dpm_thin)
        self.assertIn("Detected product: `DPM`", inventory)
        self.assertIn("Destination id: `unified_checkout`", inventory)
        self.assertNotIn("`DPM` moves to Flex", inventory)

        plan = self.inventory.draft_migration_plan(files=self.dpm_thin)
        self.assertIn("Destination id: `unified_checkout`", plan)
        self.assertIn("POST /uc/v1/sessions", plan)
        self.assertIn("uc_session", plan)

        flow = self.coverage.get_integration_flow("DPM")
        self.assertIn("uc_capture_complete", flow)
        self.assertNotIn("flex_token_payment", flow)

        mapping = next(
            row for row in load_api_catalog()["product_mappings"] if row["id"] == "sim_dpm_to_uc_flex"
        )
        self.assertEqual(mapping["destination_id"], UC_ID)
        self.assertEqual(mapping["vas"], ["Unified Checkout"])

    def test_inventory_consistency_fixtures(self) -> None:
        dpm = self.inventory.inventory_anet_integration(self.dpm_thin)
        self.assertIn("Detected product: `DPM`", dpm)
        self.assertIn("card inputs: shown", dpm)
        self.assertIn("This DPM page collects card inputs", dpm)
        self.assertNotIn("no card inputs", dpm.lower())

        sim = self.inventory.inventory_anet_integration(self.sim)
        self.assertIn("Detected product: `SIM`", sim)
        self.assertIn("no card inputs", sim.lower())

        carried = self.inventory.inventory_anet_integration(self.dpm_carried)
        self.assertIn("12.50", carried)
        self.assertIn("- country: `US`", carried)
        self.assertIn("billing/AVS: shown", carried)
        self.assertNotIn("`amount`", carried)
        self.assertNotIn("`country`", carried)
        plan = self.inventory.draft_migration_plan(files=self.dpm_carried)
        self.assertIn("12.50", plan)
        self.assertIn("Country: US", plan)
        self.assertIn("Billing/AVS: carried from the code", plan)

    def test_chat_failure_negatives(self) -> None:
        answers = json.dumps(READY_ANSWERS)
        plan = self.inventory.draft_migration_plan(
            files=self.sim, jwt_form="shared_secret", answers=answers
        )
        catalog = self.coverage.get_catalog_endpoint("uc_session", answers=answers, files=self.sim)
        self.assertIn("Replacement ready: `yes`", plan)
        self.assertIn("Ready for coding start: `yes`", catalog)

        excluded = dict(READY_ANSWERS)
        excluded["client_version"] = "exclude"
        excluded_json = json.dumps(excluded)
        excluded_plan = self.inventory.draft_migration_plan(
            files=self.sim, jwt_form="shared_secret", answers=excluded_json
        )
        excluded_catalog = self.coverage.get_catalog_endpoint(
            "uc_session", answers=excluded_json, files=self.sim
        )
        self.assertIn("Replacement ready: `no`", excluded_plan)
        self.assertIn("Ready for coding start: `no`", excluded_catalog)
        self.assertFalse(
            "Replacement ready: `yes`" in excluded_plan
            and "Ready for coding start: `no`" in excluded_catalog
        )

        english = dict(READY_ANSWERS)
        english["locale"] = "English"
        english_json = json.dumps(english)
        english_plan = self.inventory.draft_migration_plan(
            files=self.sim, jwt_form="shared_secret", answers=english_json
        )
        english_catalog = self.coverage.get_catalog_endpoint(
            "uc_session", answers=english_json, files=self.sim
        )
        self.assertIn("Replacement ready: `no`", english_plan)
        self.assertIn("Ready for coding start: `no`", english_catalog)

        enhancements = self.move.suggest_enhancements(files=self.sim)
        ids = {row["id"] for row in suggest_enhancement_rows("DPM", [])}
        auth = self.migration.get_auth_guidance("shared_secret")
        self.assertNotIn("mle_day_one", enhancements)
        self.assertNotIn("JWT with MLE from day one", enhancements)
        self.assertNotIn("mle_day_one", ids)
        self.assertIn("March 1, 2027", auth)
        self.assertIn("encryptedRequest", auth)
        self.assertNotIn("MLE is optional", auth)

        base = (
            "POST https://apitest.visaacceptance.com/uc/v1/sessions "
            "allowedPaymentTypes country locale "
            "targetOrigins https://checkout.example amount 1.00 "
            "encryptedRequest encryptedResponse RSA-OAEP-256 "
            "processingInformation.capture true AUTH_CAPTURE "
            "https://checkout.example/receipt https://checkout.example/cancel "
            "There is no dual run."
        )
        check_answers = json.dumps(
            {
                "amount": "1.00",
                "origin": "https://checkout.example",
                "receipt_url": "https://checkout.example/receipt",
                "cancel_url": "https://checkout.example/cancel",
            }
        )
        cases = {
            "uppercase": (base + ' "request-method": "POST"', "request-method is uppercase"),
            "inverted": (base + " iss is the key id and kid is the Org ID", "claims are inverted"),
            "http_origin": (
                base.replace("https://checkout.example amount", "http://checkout.example amount"),
                "not a usable https hostname",
            ),
            "ip_origin": (
                base.replace("https://checkout.example amount", "https://127.0.0.1 amount"),
                "not a usable https hostname",
            ),
            "mle": (base + " MLE is optional after a plain Sandbox 201", "MLE treatment disagrees with the lock"),
        }
        for name, (excerpt, needle) in cases.items():
            with self.subTest(name=name):
                result = self.inventory.check_replacement(
                    files=json.dumps([{"path": "session.js", "excerpt": excerpt}]),
                    product="SIM",
                    source_files=self.sim,
                    answers=check_answers,
                )
                self.assertIn("Pass: `no`", result, result)
                self.assertIn(needle, result, result)

    def test_green_harness_is_not_sample_demo_or_sandbox_proof(self) -> None:
        harness = (ROOT / "tests" / "test_demo_detection_harness.py").read_text(encoding="utf-8")
        readme = (ROOT / "tests" / "fixtures" / "demo_expectations" / "README.md").read_text(
            encoding="utf-8"
        )
        runbook = (ROOT / "docs" / "run-and-test.md").read_text(encoding="utf-8")
        self.assertIn("local scorecard", runbook)
        self.assertIn("does not finish the sample-demo ladder", runbook)
        self.assertIn("Sandbox payment", runbook)
        harness_flat = " ".join(harness.lower().split())
        readme_flat = " ".join(readme.lower().split())
        self.assertIn("not sample-demo proof", harness_flat)
        self.assertIn("not sandbox proof", harness_flat)
        self.assertIn("not sample-demo proof", readme_flat)
        self.assertIn("not sandbox proof", readme_flat)


if __name__ == "__main__":
    unittest.main()

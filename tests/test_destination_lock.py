"""Contract tests: hosted and card-on-page shapes lock to one Unified Checkout destination.

Skill, map, field map, move catalog, and inventory must agree. Destination is
not a merchant ask. Stdlib unittest. No network, no secrets.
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

from anet_vas_smb_mcp.tools import (  # noqa: E402
    CoverageToolHandler,
    InventoryToolHandler,
    MigrationToolHandler,
)
from anet_vas_smb_mcp.utils.catalog import (  # noqa: E402
    load_api_catalog,
    load_guidance_catalog,
    load_move_catalog,
)
from anet_vas_smb_mcp.utils.destination import (  # noqa: E402
    UC_ID,
    conflict_reply,
    destination_conflict,
    destination_id,
    destination_surfaces,
)
from anet_vas_smb_mcp.utils.skill_files import read_skill_text  # noqa: E402

DPM_FILES = json.dumps(
    [
        {
            "path": "form.html",
            "excerpt": (
                "Direct Post Method. Card inputs: x_card_num x_exp_date x_card_code. "
                "Amount 12.50 USD. Form posts card fields on the merchant page."
            ),
        }
    ]
)
SIM_FILES = json.dumps(
    [
        {
            "path": "public/index.html",
            "excerpt": "Amount: 1.00 USD. Gateway https://test.authorize.net/gateway/transact.dll",
        },
        {
            "path": "src/index.js",
            "excerpt": (
                'x_login, x_method: "CC", x_type: "AUTH_CAPTURE", x_amount: "1.00", '
                "x_fp_sequence, x_fp_timestamp, x_fp_hash, x_relay_response: \"FALSE\""
            ),
        },
    ]
)
ACCEPT_HOSTED_FILES = json.dumps(
    [
        {
            "path": "checkout.js",
            "excerpt": "Accept Hosted getHostedPaymentPageRequest token https://accept.authorize.net/payment/payment",
        }
    ]
)

HOSTED_SHAPES = ("SIM", "DPM", "Accept Hosted", "Accept.js")


class DestinationLockContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        load_api_catalog.cache_clear()
        load_guidance_catalog.cache_clear()
        load_move_catalog.cache_clear()
        cls.inventory = InventoryToolHandler()
        cls.migration = MigrationToolHandler()
        cls.coverage = CoverageToolHandler()

    def test_skill_locks_hosted_shapes_to_unified_checkout(self) -> None:
        skill = read_skill_text()
        hosted = read_skill_text("references/hosted-checkout.md")
        blob = f"{skill}\n{hosted}".lower()
        self.assertIn("unified checkout", blob)
        self.assertIn("flex only when unified checkout cannot", blob)
        self.assertIn("do not ask the merchant to pick destination", blob)
        self.assertIn("stop and show both", blob)
        self.assertNotIn("reply with the destination to use", blob)
        self.assertNotIn("confirm that locked fit with the user", blob)

    def test_peer_surfaces_agree_on_one_uc_destination(self) -> None:
        for product in HOSTED_SHAPES:
            with self.subTest(product=product):
                self.assertEqual(destination_id(product), UC_ID, product)
                self.assertEqual(destination_conflict(product), [], product)
                surfaces = destination_surfaces(product)
                self.assertEqual(set(surfaces.values()), {UC_ID}, surfaces)

                mapped = self.migration.map_anet_concept(product)
                self.assertIn("Destination id: `unified_checkout`", mapped, product)
                self.assertIn("Unified Checkout", mapped, product)
                self.assertNotIn("→ Unified Checkout or Flex", mapped, product)
                self.assertIn("→ Unified Checkout", mapped, product)

                field_map = self.coverage.get_field_map(product)
                self.assertIn("Destination id: `unified_checkout`", field_map, product)
                self.assertIn("POST /uc/v1/sessions", field_map, product)
                self.assertNotIn("POST /microform/v2/sessions", field_map, product)

                fit = load_move_catalog()["vas_smb_package"]["product_fit"][product]
                self.assertEqual(fit, ["unified_checkout"], product)

    def test_dpm_inventory_uses_uc_and_does_not_ask_destination(self) -> None:
        inventory = self.inventory.inventory_anet_integration(DPM_FILES)
        self.assertIn("Detected product: `DPM`", inventory)
        self.assertIn("Destination id: `unified_checkout`", inventory)
        self.assertIn("Locked destination: Unified Checkout", inventory)
        self.assertIn("Do not ask the merchant to pick", inventory)
        self.assertNotIn("`destination`", inventory)
        self.assertNotIn("Reply with the destination to use", inventory)
        self.assertIn("`DPM` moves to Unified Checkout", inventory)
        self.assertNotIn("`DPM` moves to Unified Checkout, Flex", inventory)
        self.assertNotIn("`DPM` moves to Flex", inventory)

        plan = self.inventory.draft_migration_plan(files=DPM_FILES)
        self.assertIn("Destination id: `unified_checkout`", plan)
        self.assertIn("POST /uc/v1/sessions", plan)
        self.assertNotIn("`destination`", plan)
        self.assertNotIn("Confirmed destination: unanswered", plan)
        self.assertIn("uc_session", plan)

    def test_sim_and_accept_hosted_inventory_agree_on_uc(self) -> None:
        for files, product in ((SIM_FILES, "SIM"), (ACCEPT_HOSTED_FILES, "Accept Hosted")):
            with self.subTest(product=product):
                inventory = self.inventory.inventory_anet_integration(files)
                self.assertIn(f"Detected product: `{product}`", inventory)
                self.assertIn("Destination id: `unified_checkout`", inventory)
                self.assertNotIn("`destination`", inventory)

    def test_conflict_stop_shows_both_and_does_not_ask(self) -> None:
        reply = conflict_reply(
            "DPM",
            [("map", UC_ID), ("field_map", "flex")],
        )
        self.assertIn("Destination conflict", reply)
        self.assertIn("Stop", reply)
        self.assertIn("Do not ask the merchant to pick", reply)
        self.assertIn("`map` returned `unified_checkout`", reply)
        self.assertIn("`field_map` returned `flex`", reply)
        self.assertNotIn("Reply with the destination", reply)

    def test_flex_fallback_is_not_the_default_dpm_path(self) -> None:
        flow = self.coverage.get_integration_flow("DPM")
        self.assertIn("uc_capture_complete", flow)
        self.assertIn("Destination id: `unified_checkout`", flow)
        self.assertNotIn("flex_token_payment", flow)
        mapping = load_api_catalog()["product_mappings"]
        hosted = next(row for row in mapping if row["id"] == "sim_dpm_to_uc_flex")
        self.assertEqual(hosted["destination_id"], UC_ID)
        self.assertEqual(hosted["vas"], ["Unified Checkout"])


if __name__ == "__main__":
    unittest.main()

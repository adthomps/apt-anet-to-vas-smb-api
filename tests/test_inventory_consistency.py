"""Inventory consistency: product-true questions, carried facts, AVS/CVV on UC.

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

from anet_vas_smb_mcp.tools import (  # noqa: E402
    CoverageToolHandler,
    InventoryToolHandler,
    MigrationToolHandler,
)
from anet_vas_smb_mcp.tools.move_tools import package_fit  # noqa: E402
from anet_vas_smb_mcp.utils.catalog import (  # noqa: E402
    load_api_catalog,
    load_guidance_catalog,
    load_move_catalog,
)

DPM_CARRIED = json.dumps(
    [
        {
            "path": "public/pay.html",
            "excerpt": (
                "Direct Post Method. Card inputs: x_card_num x_exp_date x_card_code. "
                "x_address x_zip x_email x_country: \"US\" Amount 12.50 USD AUTH_CAPTURE. "
                "country US. process.env.ANET_TRANSACTION_KEY"
            ),
        },
        {
            "path": "src/index.js",
            "excerpt": "posts card fields on the merchant page",
        },
    ]
)
DPM_THIN = json.dumps(
    [
        {
            "path": "form.html",
            "excerpt": "x_card_num x_exp_date hosted form post",
        }
    ]
)
SIM_THIN = json.dumps(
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


class InventoryConsistencyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        load_api_catalog.cache_clear()
        load_guidance_catalog.cache_clear()
        load_move_catalog.cache_clear()
        cls.inventory = InventoryToolHandler()
        cls.migration = MigrationToolHandler()
        cls.coverage = CoverageToolHandler()

    def test_dpm_copy_matches_card_inputs(self) -> None:
        inventory = self.inventory.inventory_anet_integration(DPM_THIN)
        self.assertIn("Detected product: `DPM`", inventory)
        self.assertIn("card inputs: shown", inventory)
        self.assertNotIn("no card inputs", inventory.lower())
        self.assertIn("This DPM page collects card inputs", inventory)
        sim = self.inventory.inventory_anet_integration(SIM_THIN)
        self.assertIn("Detected product: `SIM`", sim)
        self.assertIn("no card inputs", sim.lower())

    def test_dpm_carries_shown_facts_and_does_not_reask(self) -> None:
        inventory = self.inventory.inventory_anet_integration(DPM_CARRIED)
        self.assertIn("Detected product: `DPM`", inventory)
        self.assertIn("12.50", inventory)
        self.assertIn("USD", inventory)
        self.assertIn("- country: `US`", inventory)
        self.assertIn("billing/AVS: shown", inventory)
        self.assertIn("CVV: shown", inventory)
        self.assertIn("process environment variables", inventory)
        self.assertNotIn("`destination`", inventory)
        self.assertNotIn("`amount`", inventory)
        self.assertNotIn("`currency`", inventory)
        self.assertNotIn("`country`", inventory)
        self.assertNotIn("`collect_billing`", inventory)
        self.assertNotIn("`collect_email`", inventory)
        self.assertNotIn("`secret_store`", inventory)

        plan = self.inventory.draft_migration_plan(files=DPM_CARRIED)
        self.assertIn("12.50", plan)
        self.assertIn("Country: US", plan)
        self.assertIn("Billing/AVS: carried from the code", plan)
        self.assertIn("CVV: carried from the code", plan)
        self.assertIn("Secret store:", plan)
        self.assertIn("process environment variables", plan)
        self.assertNotIn("`destination`", plan)
        self.assertNotIn("`country`", plan)
        self.assertNotIn("`amount`", plan)
        self.assertNotIn("`collect_billing`", plan)
        self.assertNotIn("`collect_email`", plan)

    def test_missing_facts_are_still_asked(self) -> None:
        thin = self.inventory.inventory_anet_integration(DPM_THIN)
        self.assertIn("`amount`", thin)
        self.assertIn("`currency`", thin)
        self.assertIn("`country`", thin)
        self.assertNotIn("`collect_billing`", thin)
        self.assertNotIn("`collect_email`", thin)
        self.assertIn("`checkout_layout`", thin)
        self.assertIn("`add_payment_types`", thin)
        self.assertIn("`payer_auth`", thin)
        self.assertIn("`save_credentials`", thin)
        self.assertIn("`send_receipt_email`", thin)
        self.assertIn("`secret_store`", thin)
        sim = self.inventory.draft_migration_plan(files=SIM_THIN)
        self.assertIn("`country`", sim)
        self.assertNotIn("`amount`", sim)
        self.assertNotIn("`destination`", sim)

    def test_avs_cvv_stay_on_unified_checkout_for_dpm(self) -> None:
        inventory = self.inventory.inventory_anet_integration(DPM_CARRIED)
        self.assertIn("`CVV`", inventory)
        self.assertIn("`AVS`", inventory)
        self.assertIn("`DPM` moves to Unified Checkout", inventory)
        self.assertIn("`AVS` moves to Unified Checkout", inventory)
        self.assertIn("`CVV` moves to Unified Checkout", inventory)
        self.assertNotIn("`AVS` moves to REST API", inventory)
        self.assertNotIn("`CVV` moves to REST API", inventory)
        self.assertIn("Stays on the locked Unified Checkout path", inventory)

        rows = {row["item"]: row["capabilities"] for row in package_fit("DPM", [{"id": "AVS"}, {"id": "CVV"}])}
        self.assertEqual(rows["DPM"], ["Unified Checkout"])
        self.assertEqual(rows["AVS"], ["Unified Checkout"])
        self.assertEqual(rows["CVV"], ["Unified Checkout"])

        field_map = self.coverage.get_field_map("AVS")
        self.assertIn("Unified Checkout", field_map)
        self.assertIn("keeps AVS on Unified Checkout", field_map)
        mapped = self.migration.map_anet_concept("DPM")
        self.assertIn("Destination id: `unified_checkout`", mapped)


if __name__ == "__main__":
    unittest.main()

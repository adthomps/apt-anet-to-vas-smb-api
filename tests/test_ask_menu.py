"""Ask menu: Adam's session asks, no MLE enhancement, no re-ask of carried facts.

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

from anet_vas_smb_mcp.tools import InventoryToolHandler, MoveToolHandler  # noqa: E402
from anet_vas_smb_mcp.tools.move_tools import suggest_enhancement_rows  # noqa: E402
from anet_vas_smb_mcp.utils.catalog import (  # noqa: E402
    load_api_catalog,
    load_guidance_catalog,
    load_move_catalog,
)
from anet_vas_smb_mcp.utils.ready_answers import answer_status  # noqa: E402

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
SIM_DECIDED = json.dumps(
    [
        {
            "path": "public/index.html",
            "excerpt": (
                "Amount: 1.00 USD. locale: \"en_US\". Origin https://shop.example "
                "Gateway https://test.authorize.net/gateway/transact.dll "
                "x_receipt_link_url: \"https://shop.example/receipt\" "
                "x_cancel_url: \"https://shop.example/cancel\" "
                "x_email_customer: \"TRUE\" 3-D Secure payerAuthentication. "
                "x_country: \"US\""
            ),
        },
        {
            "path": "src/index.js",
            "excerpt": (
                'x_login, x_method: "CC", x_type: "AUTH_CAPTURE", x_amount: "1.00", '
                "x_fp_sequence, x_fp_timestamp, x_fp_hash, x_relay_response: \"FALSE\", "
                "process.env.ANET_TRANSACTION_KEY, shared_secret JWT"
            ),
        },
    ]
)
CIM_SIM = json.dumps(
    [
        {
            "path": "public/index.html",
            "excerpt": (
                "Amount: 1.00 USD. Gateway https://test.authorize.net/gateway/transact.dll "
                "createCustomerProfileRequest customerProfileId CIM"
            ),
        },
        {
            "path": "src/index.js",
            "excerpt": (
                'x_login, x_method: "CC", x_type: "AUTH_CAPTURE", x_amount: "1.00", '
                "x_fp_sequence, x_fp_timestamp, x_fp_hash"
            ),
        },
    ]
)
READY = {
    "country": "US",
    "locale": "en_US",
    "origin": "https://checkout.example",
    "receipt_url": "https://checkout.example/receipt",
    "cancel_url": "https://checkout.example/cancel",
    "checkout_layout": "Pay button",
    "add_payment_types": "no",
    "save_credentials": "no",
    "payer_auth": "no",
    "fulfillment_needs_webhook": "wait",
    "send_receipt_email": "no",
    "partner_integration": "no",
    "secret_store": "process environment variables",
    "jwt_form": "shared_secret",
}


class AskMenuTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        load_api_catalog.cache_clear()
        load_guidance_catalog.cache_clear()
        load_move_catalog.cache_clear()
        cls.inventory = InventoryToolHandler()
        cls.move = MoveToolHandler()

    def test_thin_sim_asks_menu_and_does_not_reask_locks(self) -> None:
        inventory = self.inventory.inventory_anet_integration(SIM_THIN)
        self.assertIn("`jwt_form`", inventory)
        self.assertIn("`checkout_layout`", inventory)
        self.assertIn("`add_payment_types`", inventory)
        self.assertIn("`payer_auth`", inventory)
        self.assertIn("`save_credentials`", inventory)
        self.assertIn("`send_receipt_email`", inventory)
        self.assertIn("`fulfillment_needs_webhook`", inventory)
        self.assertIn("`locale`", inventory)
        self.assertIn("`origin`", inventory)
        self.assertIn("`receipt_url`", inventory)
        self.assertIn("`cancel_url`", inventory)
        self.assertIn("`country`", inventory)
        self.assertIn("`secret_store`", inventory)
        self.assertNotIn("`destination`", inventory)
        self.assertNotIn("`amount`", inventory)
        self.assertNotIn("`currency`", inventory)
        self.assertNotIn("`collect_billing`", inventory)
        self.assertNotIn("`collect_email`", inventory)
        self.assertNotIn("`collect_shipping`", inventory)
        self.assertNotIn("`fraud`", inventory)
        self.assertNotIn("HTTP Signature", inventory.split("## Open questions", 1)[-1])
        self.assertNotIn("skip MLE", inventory.lower().split("## open questions", 1)[-1])
        enhancements = self.move.suggest_enhancements(files=SIM_THIN)
        self.assertNotIn("Checkout layout", enhancements)
        self.assertIn("Apple Pay, Google Pay, and Click to Pay", enhancements)
        self.assertIn("3DS / Payer Authentication", enhancements)
        self.assertIn("Saved payment method", enhancements)
        self.assertIn("Merchant receipt email", enhancements)
        self.assertNotIn("mle_day_one", enhancements)
        self.assertNotIn("JWT with MLE from day one", enhancements)
        self.assertNotIn("Webhooks for payment", enhancements)

    def test_shown_facts_are_not_asked(self) -> None:
        inventory = self.inventory.inventory_anet_integration(SIM_DECIDED)
        self.assertNotIn("`locale`", inventory)
        self.assertNotIn("`origin`", inventory)
        self.assertNotIn("`receipt_url`", inventory)
        self.assertNotIn("`cancel_url`", inventory)
        self.assertNotIn("`country`", inventory)
        self.assertNotIn("`payer_auth`", inventory)
        self.assertNotIn("`send_receipt_email`", inventory)
        self.assertNotIn("`secret_store`", inventory)
        self.assertIn("`checkout_layout`", inventory)
        self.assertIn("`add_payment_types`", inventory)
        self.assertIn("`fulfillment_needs_webhook`", inventory)

    def test_cim_ack_without_invented_export_steps(self) -> None:
        inventory = self.inventory.inventory_anet_integration(CIM_SIM)
        self.assertIn("`cim_arb_manual_move_ack`", inventory)
        self.assertIn("does not invent those steps", inventory)
        self.assertNotIn("`save_credentials`", inventory)
        questions = inventory.split("## Open questions", 1)[-1].lower()
        self.assertNotIn("export", questions)
        self.assertNotIn("download the profiles", questions)

    def test_free_text_does_not_clear_menu_asks(self) -> None:
        answers = dict(READY)
        answers["add_payment_types"] = "maybe"
        answers["checkout_layout"] = "whatever"
        plan = self.inventory.draft_migration_plan(files=SIM_THIN, answers=json.dumps(answers))
        self.assertIn("Replacement ready: `no`", plan)
        self.assertIn("`add_payment_types`", plan)
        self.assertIn("`checkout_layout`", plan)
        self.assertEqual(answer_status("add_payment_types", "no"), (True, "no"))
        self.assertEqual(answer_status("checkout_layout", "Pay button"), (True, "pay_button"))

    def test_webhook_enhancement_only_when_fulfillment_cannot_wait(self) -> None:
        ids = {row["id"] for row in suggest_enhancement_rows("SIM", [])}
        self.assertNotIn("webhooks", ids)
        self.assertNotIn("checkout_layout", ids)
        self.assertIn("wallets_in_uc", ids)
        self.assertNotIn("mle_day_one", ids)
        waiting = {
            row["id"]
            for row in suggest_enhancement_rows("SIM", [], answers={"fulfillment_needs_webhook": "webhook"})
        }
        self.assertIn("webhooks", waiting)

    def test_ready_plan_with_menu_answers(self) -> None:
        plan = self.inventory.draft_migration_plan(files=SIM_THIN, answers=json.dumps(READY))
        self.assertIn("Replacement ready: `yes`", plan)
        self.assertNotIn("`checkout_layout`", plan)


if __name__ == "__main__":
    unittest.main()

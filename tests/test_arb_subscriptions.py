"""ARB-only code locks to Subscriptions REST. No charge product. No invented export steps."""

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
from anet_vas_smb_mcp.tools.catalog_endpoint import get_catalog_endpoint  # noqa: E402
from anet_vas_smb_mcp.utils.destination import destination_conflict, destination_id  # noqa: E402
from anet_vas_smb_mcp.utils.questionnaire import lock_for_claim  # noqa: E402
from anet_vas_smb_mcp.utils.structured import summary_fields  # noqa: E402

ARB_ONLY = json.dumps(
    [
        {
            "path": "create_subscription.js",
            "excerpt": (ROOT / "tests/fixtures/demo_excerpts/arb/create_subscription.js").read_text(
                encoding="utf-8"
            ),
        }
    ]
)
ARB_BESIDE_CHARGE = json.dumps(
    [
        {
            "path": "charge.js",
            "excerpt": (
                "createTransactionRequest authCaptureTransaction amount 9.99 "
                "ARBCreateSubscriptionRequest customerProfileId "
                "https://apitest.authorize.net/xml/v1/request.api"
            ),
        }
    ]
)
ANSWERS_NO_ACK = json.dumps(
    {
        "jwt_form": "shared_secret",
        "language": "javascript",
        "environment": "sandbox",
        "secret_store": "process.env",
        "partner_integration": "no",
        "currency": "USD",
    }
)
ANSWERS = json.dumps(
    {
        "jwt_form": "shared_secret",
        "language": "javascript",
        "environment": "sandbox",
        "secret_store": "process.env",
        "partner_integration": "no",
        "currency": "USD",
        "cim_arb_manual_move_ack": "yes",
    }
)
RBS_REPLACEMENT = json.dumps(
    [
        {
            "path": "src/rbs.js",
            "excerpt": (
                "Authorization JWT POST /rbs/v1/plans POST /rbs/v1/subscriptions "
                "POST /tms/v2/customers encryptedRequest encryptedResponse RSA-OAEP-256"
            ),
        }
    ]
)


class ArbSubscriptionsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.inventory = InventoryToolHandler()
        self.coverage = CoverageToolHandler()
        self.migration = MigrationToolHandler()

    def test_claim_locks_subscriptions(self) -> None:
        self.assertEqual(lock_for_claim({"product": "ARB"}), "subscriptions")
        self.assertEqual(destination_id("ARB"), "subscriptions")

    def test_inventory_names_arb_and_asks_ack_without_charge_product(self) -> None:
        out = self.inventory.inventory_anet_integration(ARB_ONLY)
        self.assertIn("Detected product: `ARB`", out)
        self.assertIn("Destination id: `subscriptions`", out)
        self.assertIn("Subscriptions REST", out)
        self.assertIn("`ARB`", out)
        self.assertIn("official PCI-compliant data transfer", out)
        self.assertIn("does not invent those steps", out)
        self.assertIn("Do not teach ARB numeric limits", out)
        self.assertIn("`cim_arb_manual_move_ack`", out)
        self.assertIn("`jwt_form`", out)
        self.assertIn("`currency`", out)
        self.assertNotIn("Detected product: `ANET API`", out)
        self.assertNotIn("Detected product: `AIM`", out)
        self.assertNotIn("Detected product: `unidentified`", out)
        self.assertNotIn("Which Authorize.Net payment integration", out)
        self.assertNotIn("`q_product_names`", out)
        self.assertNotIn("12 months", out)
        self.assertEqual(destination_conflict("ARB"), [])

    def test_plan_stays_unlocked_until_ack_then_locks_subscriptions(self) -> None:
        before = self.inventory.draft_migration_plan(files=ARB_ONLY, answers=ANSWERS_NO_ACK)
        self.assertIn("Identified product: `ARB`", before)
        self.assertIn("`cim_arb_manual_move_ack`", before)
        self.assertIn("Replacement ready: `no`", before)
        self.assertNotIn("export the", before.lower())
        after = self.inventory.draft_migration_plan(files=ARB_ONLY, answers=ANSWERS)
        self.assertIn("Identified product: `ARB`", after)
        self.assertIn("Destination id: `subscriptions`", after)
        self.assertIn("Subscriptions REST", after)
        self.assertNotIn("Destination id: `rest_api`", after)
        self.assertNotIn("Destination id: `unified_checkout`", after)

    def test_lookups_stay_on_subscriptions(self) -> None:
        mapped = self.migration.map_anet_concept("ARB", files=ARB_ONLY)
        self.assertIn("Subscriptions REST", mapped)
        field = self.coverage.get_field_map("ARB", files=ARB_ONLY)
        self.assertIn("Destination id: `subscriptions`", field)
        flow = self.coverage.get_integration_flow("arb_to_rbs", files=ARB_ONLY)
        self.assertIn("/rbs/v1", flow)
        refused = self.coverage.get_integration_flow("uc_capture_complete", files=ARB_ONLY)
        self.assertIn("Flow refused", refused)
        catalog = get_catalog_endpoint("POST /pts/v2/payments", files=ARB_ONLY)
        self.assertIn("/rbs/v1", catalog)
        self.assertNotIn("Endpoint id: `payment_sale`", catalog.split("Next:", 1)[0])

    def test_charge_beside_arb_stays_anet_api(self) -> None:
        out = self.inventory.inventory_anet_integration(ARB_BESIDE_CHARGE)
        self.assertIn("Detected product: `ANET API`", out)
        self.assertIn("Destination id: `rest_api`", out)
        self.assertIn("`ARB`", out)
        self.assertNotIn("Detected product: `ARB`", out)

    def test_check_replacement_requires_ack_and_rbs(self) -> None:
        blocked = self.inventory.check_replacement(
            RBS_REPLACEMENT,
            answers=ANSWERS_NO_ACK,
            source_files=ARB_ONLY,
        )
        self.assertIn("Pass: `no`", blocked)
        self.assertIn("acknowledgment is unanswered", blocked)
        leftover = self.inventory.check_replacement(
            ARB_ONLY,
            answers=ANSWERS,
            source_files=ARB_ONLY,
        )
        self.assertIn("Pass: `no`", leftover)
        self.assertIn("ARB subscription calls are still present", leftover)
        charged = self.inventory.check_replacement(
            json.dumps(
                [
                    {
                        "path": "src/pay.js",
                        "excerpt": "POST /rbs/v1/subscriptions POST /pts/v2/payments JWT",
                    }
                ]
            ),
            answers=ANSWERS,
            source_files=ARB_ONLY,
        )
        self.assertIn("no payment action", charged)
        ok = self.inventory.check_replacement(
            RBS_REPLACEMENT,
            answers=ANSWERS,
            source_files=ARB_ONLY,
        )
        self.assertIn("Subscriptions REST checks: applied", ok)
        self.assertNotIn("Payment path missing", ok)
        self.assertNotIn("Session field missing: allowedpaymenttypes", ok)

    def test_structured_fields_keep_eval_product_null(self) -> None:
        fields = summary_fields("ARB", {}, [], [])
        self.assertIsNone(fields["product"])
        self.assertEqual(fields["detected_integration"], "ARB")
        self.assertEqual(fields["destination_id"], "subscriptions")

    def test_code_template_refuses_payment_start(self) -> None:
        refused = self.migration.get_code_template(
            "basic_payment",
            language="javascript",
            files=ARB_ONLY,
            answers=ANSWERS,
            jwt_form="shared_secret",
        )
        self.assertIn("Coding start refused", refused)
        self.assertIn("Subscriptions REST", refused)


if __name__ == "__main__":
    unittest.main()

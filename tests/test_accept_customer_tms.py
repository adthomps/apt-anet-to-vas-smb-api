"""Accept Customer locks to TMS REST manage. No charge. No Unified Checkout."""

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
from anet_vas_smb_mcp.utils.catalog import load_catalog_endpoints  # noqa: E402
from anet_vas_smb_mcp.utils.destination import destination_conflict, destination_id  # noqa: E402
from anet_vas_smb_mcp.utils.questionnaire import lock_for_claim  # noqa: E402

ACCEPT_CUSTOMER = json.dumps(
    [
        {
            "path": "src/index.js",
            "excerpt": (
                "getHostedProfilePageRequest customerProfileId "
                "https://test.authorize.net/customer/manage"
            ),
        }
    ]
)
ACCEPT_CUSTOMER_SHIPPING = json.dumps(
    [
        {
            "path": "src/index.js",
            "excerpt": (
                "getHostedProfilePageRequest customerProfileId shipTo "
                "https://test.authorize.net/customer/manage"
            ),
        }
    ]
)
ANSWERS = json.dumps(
    {
        "jwt_form": "shared_secret",
        "language": "javascript",
        "environment": "sandbox",
        "secret_store": "process.env",
        "partner_integration": "no",
        "cim_arb_manual_move_ack": "yes",
    }
)
TMS_REPLACEMENT = json.dumps(
    [
        {
            "path": "src/tms.js",
            "excerpt": (
                "Authorization JWT GET /tms/v2/customers/{customerTokenId} "
                "PATCH /tms/v2/customers/{customerTokenId} "
                "DELETE /tms/v2/customers/{customerTokenId} "
                "POST /tms/v2/customers/{customerTokenId}/payment-instruments "
                "encryptedRequest encryptedResponse RSA-OAEP-256"
            ),
        }
    ]
)


class AcceptCustomerTmsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.inventory = InventoryToolHandler()
        self.coverage = CoverageToolHandler()
        self.migration = MigrationToolHandler()

    def test_claim_does_not_lock_unified_checkout(self) -> None:
        self.assertEqual(lock_for_claim({"product": "Accept Customer"}), "tms")
        self.assertEqual(
            lock_for_claim({"q_product_names": "Accept Customer", "q_card_entry": "hosted"}),
            "tms",
        )
        self.assertEqual(destination_id("Accept Customer"), "tms")

    def test_inventory_locks_tms_manage(self) -> None:
        out = self.inventory.inventory_anet_integration(ACCEPT_CUSTOMER)
        self.assertIn("Detected product: `Accept Customer`", out)
        self.assertIn("Destination id: `tms`", out)
        self.assertIn("TMS REST manage", out)
        self.assertNotIn("Destination id: `unified_checkout`", out)
        self.assertNotIn("Which Authorize.Net payment integration", out)
        self.assertIn("`cim_arb_manual_move_ack`", out)
        self.assertEqual(destination_conflict("Accept Customer"), [])

    def test_plan_has_manage_verbs_and_no_charge(self) -> None:
        plan = self.inventory.draft_migration_plan(files=ACCEPT_CUSTOMER, answers=ANSWERS)
        self.assertIn("TMS REST manage", plan)
        self.assertIn("`GET /tms/v2/customers/{customerTokenId}`", plan)
        self.assertIn("`PATCH /tms/v2/customers/{customerTokenId}`", plan)
        self.assertIn("`DELETE /tms/v2/customers/{customerTokenId}`", plan)
        self.assertNotIn("Charge saved cards", plan)
        self.assertNotIn("a charge with the token succeeds", plan)
        self.assertNotIn("Destination id: `unified_checkout`", plan)
        self.assertIn("Destination id: `tms`", plan)

    def test_shipping_paths_when_form_manages_shipping(self) -> None:
        plan = self.inventory.draft_migration_plan(files=ACCEPT_CUSTOMER_SHIPPING, answers=ANSWERS)
        self.assertIn("`POST /tms/v2/customers/{customerTokenId}/shipping-addresses`", plan)
        plain = self.inventory.draft_migration_plan(files=ACCEPT_CUSTOMER, answers=ANSWERS)
        self.assertNotIn("shipping-addresses", plain)

    def test_lookups_stay_on_tms(self) -> None:
        mapped = self.migration.map_anet_concept("Accept Customer", files=ACCEPT_CUSTOMER)
        self.assertIn("TMS REST manage", mapped)
        self.assertNotIn("Destination id: `unified_checkout`", mapped)
        field = self.coverage.get_field_map("Accept Customer", files=ACCEPT_CUSTOMER)
        self.assertIn("Destination id: `tms`", field)
        self.assertTrue(field.split("## `", 1)[1].startswith("cim`"))
        self.assertNotIn("## `aim_anet_api`", field)
        cim = self.coverage.get_field_map("CIM", files=ACCEPT_CUSTOMER)
        self.assertTrue(cim.split("## `", 1)[1].startswith("cim`"))
        self.assertNotIn("## `aim_anet_api`", cim)
        self.assertIn("/tms/v2/customers/{customerTokenId}/payment-instruments", cim)
        self.assertNotIn("POST /pts/v2/payments", cim)
        payment = self.coverage.get_field_map("AIM", files=ACCEPT_CUSTOMER)
        self.assertTrue(payment.split("## `", 1)[1].startswith("cim`"))
        self.assertNotIn("## `aim_anet_api`", payment)
        self.assertNotIn("POST /pts/v2/payments", payment)
        flow = self.coverage.get_integration_flow("cim_to_tms", files=ACCEPT_CUSTOMER)
        self.assertIn("TMS", flow)
        self.assertNotIn("Charge with POST /pts/v2/payments", flow)
        refused = self.coverage.get_integration_flow("uc_capture_complete", files=ACCEPT_CUSTOMER)
        self.assertIn("Flow refused", refused)
        catalog = get_catalog_endpoint("uc_session", files=ACCEPT_CUSTOMER)
        self.assertIn("/tms/v2/customers", catalog)
        self.assertNotIn("/uc/v1/sessions", catalog.split("Next:", 1)[0])

    def test_check_replacement_skips_uc_and_requires_tms(self) -> None:
        leftover = self.inventory.check_replacement(
            ACCEPT_CUSTOMER,
            answers=ANSWERS,
            source_files=ACCEPT_CUSTOMER,
        )
        self.assertIn("Pass: `no`", leftover)
        self.assertIn("Unified Checkout session checks: not applied", leftover)
        self.assertIn("TMS manage checks: applied", leftover)
        self.assertIn("Accept Customer hosted profile page is still present", leftover)
        charged = self.inventory.check_replacement(
            json.dumps(
                [
                    {
                        "path": "src/pay.js",
                        "excerpt": "POST /tms/v2/customers POST /pts/v2/payments JWT",
                    }
                ]
            ),
            answers=ANSWERS,
            source_files=ACCEPT_CUSTOMER,
        )
        self.assertIn("no payment action", charged)
        ok = self.inventory.check_replacement(
            TMS_REPLACEMENT,
            answers=ANSWERS,
            source_files=ACCEPT_CUSTOMER,
        )
        self.assertIn("Unified Checkout session checks: not applied", ok)
        self.assertNotIn("Session field missing: allowedpaymenttypes", ok)
        self.assertNotIn("Payment path missing", ok)
        self.assertNotIn("MLE shapes missing on the TMS manage POST or PATCH.", ok)
        missing_mle = self.inventory.check_replacement(
            json.dumps(
                [
                    {
                        "path": "src/tms.js",
                        "excerpt": (
                            "Authorization JWT POST /tms/v2/customers "
                            "PATCH /tms/v2/customers/{customerTokenId}"
                        ),
                    }
                ]
            ),
            answers=ANSWERS,
            source_files=ACCEPT_CUSTOMER,
        )
        self.assertIn("Pass: `no`", missing_mle)
        self.assertIn("MLE shapes missing on the TMS manage POST or PATCH.", missing_mle)

    def test_structured_product_names_accept_customer(self) -> None:
        from anet_vas_smb_mcp.utils.structured import summary_fields

        fields = summary_fields("Accept Customer", {}, [], [])
        self.assertEqual(fields["product"], "Accept Customer")
        self.assertEqual(fields["detected_integration"], "Accept Customer")
        self.assertEqual(fields["destination_id"], "tms")

    def test_code_template_refuses_payment_start(self) -> None:
        refused = self.migration.get_code_template(
            "basic_payment",
            language="javascript",
            files=ACCEPT_CUSTOMER,
            answers=ANSWERS,
            jwt_form="shared_secret",
        )
        self.assertIn("Coding start refused", refused)
        self.assertIn("TMS REST manage", refused)

    def test_catalog_has_curated_manage_rows(self) -> None:
        ids = {row["id"] for row in load_catalog_endpoints()["endpoints"]}
        for needed in (
            "tms_customer_get",
            "tms_customer_update",
            "tms_customer_delete",
            "tms_payment_instrument_get",
            "tms_payment_instrument_update",
            "tms_payment_instrument_delete",
            "tms_shipping_address_create",
        ):
            self.assertIn(needed, ids)


if __name__ == "__main__":
    unittest.main()

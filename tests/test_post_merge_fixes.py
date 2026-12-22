"""Post-merge MCP contract fixes. No network, no secrets, no payment send."""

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
    BlueprintToolHandler,
    CoverageToolHandler,
    InventoryToolHandler,
    MigrationToolHandler,
    MoveToolHandler,
)
from anet_vas_smb_mcp.tools.catalog_endpoint import get_catalog_endpoint  # noqa: E402
from anet_vas_smb_mcp.tools.inventory_tools import _collect_facts  # noqa: E402
from anet_vas_smb_mcp.tools.supervised_tools import SupervisedToolHandler  # noqa: E402
from anet_vas_smb_mcp.utils.questionnaire import claimed_product, questionnaire_complete  # noqa: E402
from anet_vas_smb_mcp.utils.ready_answers import normalize_origin  # noqa: E402

UNIDENTIFIED = json.dumps(
    [{"path": "src/pay.js", "excerpt": "const login = process.env.ANET_API_LOGIN; // authorize.net client without a product shape"}]
)
ACCEPT_CUSTOMER = json.dumps(
    [
        {
            "path": "src/index.js",
            "excerpt": "getHostedProfilePageRequest customerProfileId https://test.authorize.net/customer/manage",
        }
    ]
)
SIM_FILES = json.dumps(
    [
        {
            "path": "public/index.html",
            "excerpt": (
                "SIM fingerprint x_fp_hash x_fp_sequence x_fp_timestamp x_login "
                "https://test.authorize.net/gateway/transact.dll x_amount 19.99"
            ),
        }
    ]
)
FLEX_SIM = json.dumps(
    [
        {
            "path": "public/index.html",
            "excerpt": (
                "SIM fingerprint x_fp_hash x_fp_sequence x_fp_timestamp x_login "
                "https://test.authorize.net/gateway/transact.dll unified checkout cannot"
            ),
        }
    ]
)
AIM_XML = json.dumps(
    [
        {
            "path": "charge.xml",
            "excerpt": (
                "<createTransactionRequest><transactionType>authCaptureTransaction</transactionType>"
                "<amount>4.50</amount></createTransactionRequest>"
            ),
        }
    ]
)
PARTNER_JSON = json.dumps(
    [{"path": "config/merchant.json", "excerpt": '{"not_present":["CIM"],"cfg":[{"solutionId":"AAA100302"}]}'}]
)
SIMPLE_CLAIM = json.dumps({"q_product_names": "Simple Checkout"})
QUESTIONNAIRE_REST = {
    "q_intent": "take a payment",
    "q_plugin_or_custom": "custom code",
    "q_saved_cards": "no",
}


class PostMergeFixTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.inventory = InventoryToolHandler()
        cls.coverage = CoverageToolHandler()
        cls.migration = MigrationToolHandler()
        cls.blueprint = BlueprintToolHandler()
        cls.move = MoveToolHandler()
        cls.supervised = SupervisedToolHandler(cls.inventory)

    def test_hosted_claim_does_not_invent_sim(self) -> None:
        out = self.inventory.inventory_anet_integration(
            ACCEPT_CUSTOMER, answers=json.dumps({"q_card_entry": "on an Authorize.Net page"})
        )
        self.assertIn("Detected product: `Accept Customer`", out)
        self.assertNotIn("Detected product: `SIM`", out)
        self.assertNotIn("User claim: `SIM`", out)
        self.assertIn("Claimed card-entry shape: `hosted`", out)
        self.assertIn("Destination id: `tms`", out)
        self.assertNotIn("Destination id: `unified_checkout`", out)
        self.assertNotIn("`q_intent`", out)
        self.assertNotIn("Which Authorize.Net payment integration", out)

    def test_accept_customer_claim_keeps_label(self) -> None:
        out = self.inventory.inventory_anet_integration(
            UNIDENTIFIED, answers=json.dumps({"product": "Accept Customer"})
        )
        self.assertIn("User claim: `Accept Customer`", out)
        self.assertNotIn("User claim: `SIM`", out)
        self.assertIn("Destination id: `tms`", out)
        self.assertNotIn("Destination id: `unified_checkout`", out)
        self.assertIn("`q_product_names`", out)

    def test_questionnaire_stays_needed_to_start(self) -> None:
        first = self.inventory.inventory_anet_integration(UNIDENTIFIED)
        self.assertIn("### Needed to start", first)
        start = first.split("### Needed to start", 1)[1].split("### Needed before go-live", 1)[0]
        self.assertIn("`q_intent`", start)
        second = self.inventory.inventory_anet_integration(
            UNIDENTIFIED, answers=json.dumps({"q_intent": "take a payment"})
        )
        self.assertIn("`q_card_entry`", second)
        self.assertIn("`q_product_names`", second)
        self.assertFalse(questionnaire_complete({"product": "SIM"}))

    def test_empty_excerpt_waits_for_assessment(self) -> None:
        empty = json.dumps([{"path": "app.py", "excerpt": "def hello():\n    return 'catalog only'"}])
        out = self.inventory.inventory_anet_integration(empty)
        self.assertNotIn("`q_intent`", out)
        self.assertIn("still wants a move assessment", out)
        asked = self.inventory.inventory_anet_integration(empty, answers=json.dumps({"wants_assessment": "yes"}))
        self.assertIn("`q_intent`", asked)

    def test_saved_cards_yes_asks_ack_without_companions(self) -> None:
        out = self.inventory.inventory_anet_integration(
            UNIDENTIFIED, answers=json.dumps({"q_saved_cards": "yes"})
        )
        self.assertIn("`cim_arb_manual_move_ack`", out)
        self.assertIn("does not invent", out.lower())
        self.assertNotIn("export steps:", out.lower())

    def test_simple_checkout_questionnaire_name(self) -> None:
        self.assertEqual(claimed_product({"q_product_names": "Simple Checkout"}), "Simple Checkout")
        out = self.inventory.inventory_anet_integration(UNIDENTIFIED, answers=SIMPLE_CLAIM)
        self.assertIn("pay_by_link", out)
        self.assertNotIn("unified_checkout", out.split("## Next calls", 1)[0])
        self.assertNotIn("User claim: `SIM`", out)

    def test_payment_field_map_is_rest_only(self) -> None:
        mapped = self.coverage.get_field_map("payment")
        self.assertIn("aim_anet_api", mapped)
        self.assertNotIn("sim_dpm", mapped)
        self.assertNotIn("pay_by_link", mapped.lower())

    def test_accept_js_flow_token(self) -> None:
        flow = self.coverage.get_integration_flow("accept_js")
        self.assertIn("uc_capture_complete", flow)
        self.assertIn("unified_checkout", flow)

    def test_catalog_refuses_unidentified_and_rewrites_paths(self) -> None:
        refused = get_catalog_endpoint("uc_session", files=UNIDENTIFIED)
        self.assertIn("Catalog endpoint refused", refused)
        self.assertNotIn("POST /uc/v1/sessions", refused)
        sim_sale = get_catalog_endpoint("payment_sale", files=SIM_FILES)
        self.assertIn("/uc/v1/sessions", sim_sale)
        aim_token = get_catalog_endpoint("payment_token", files=AIM_XML)
        self.assertIn("/pts/v2/payments", aim_token)
        self.assertNotIn("payment_token", aim_token.split("##", 1)[0])

    def test_flex_lock_follows_later_tools(self) -> None:
        answers = json.dumps({"uc_cannot": "yes"})
        inv = self.inventory.inventory_anet_integration(SIM_FILES, answers=answers)
        self.assertIn("Destination id: `flex`", inv)
        mapped = self.migration.map_anet_concept("SIM", files=SIM_FILES, answers=answers)
        fields = self.coverage.get_field_map("SIM", files=SIM_FILES, answers=answers)
        flow = self.coverage.get_integration_flow("SIM", files=SIM_FILES, answers=answers)
        catalog = get_catalog_endpoint("uc_session", files=SIM_FILES, answers=answers)
        plan = self.inventory.draft_migration_plan(files=SIM_FILES, answers=answers)
        for blob in (mapped, fields, flow, catalog, plan):
            self.assertIn("flex", blob.lower())
        self.assertIn("/microform/v2/sessions", catalog)
        self.assertNotIn("`checkout_layout`", plan)
        ordinary = get_catalog_endpoint("flex_session", files=SIM_FILES)
        self.assertIn("/uc/v1/sessions", ordinary)

    def test_aim_xml_amount_is_carried(self) -> None:
        out = self.inventory.inventory_anet_integration(AIM_XML)
        self.assertIn("4.50", out)
        plan = self.inventory.draft_migration_plan(files=AIM_XML)
        self.assertIn("4.50", plan)
        facts = _collect_facts(json.loads(AIM_XML))
        self.assertEqual(facts.get("amount"), "4.50")

    def test_check_replacement_source_wins_and_rest_needs_mle(self) -> None:
        conflict = self.inventory.check_replacement(
            json.dumps([{"path": "pay.js", "excerpt": "POST /pts/v2/payments amount 19.99"}]),
            product="AIM",
            source_files=SIM_FILES,
        )
        self.assertIn("Identification conflict", conflict)
        rest = self.inventory.check_replacement(
            json.dumps(
                [
                    {
                        "path": "pay.js",
                        "excerpt": "POST /pts/v2/payments AUTH_CAPTURE amount 4.50 Authorization JWT",
                    }
                ]
            ),
            product="ANET API",
            source_files=AIM_XML,
            answers=json.dumps({"partner_integration": "no", "amount": "4.50"}),
        )
        self.assertIn("Pass: `no`", rest)
        self.assertIn("MLE", rest)

    def test_nested_partner_json_asks_solution_id(self) -> None:
        out = self.inventory.inventory_anet_integration(PARTNER_JSON)
        self.assertIn("`vas_solution_id`", out)
        self.assertNotIn("AAA100302", out.split("## Open questions", 1)[0])

    def test_copied_solution_id_and_added_after_no(self) -> None:
        copied = self.inventory.check_replacement(
            json.dumps(
                [
                    {
                        "path": "pay.js",
                        "excerpt": (
                            'POST /uc/v1/sessions allowedPaymentTypes targetOrigins https://checkout.example '
                            'encryptedRequest encryptedResponse RSA-OAEP-256 SOLUTION_ID = "AAA100302" solutionId'
                        ),
                    }
                ]
            ),
            source_files=json.dumps(
                [
                    {
                        "path": "public/index.html",
                        "excerpt": (
                            "SIM fingerprint x_fp_hash x_fp_sequence x_fp_timestamp x_login "
                            'https://test.authorize.net/gateway/transact.dll SOLUTION_ID = "AAA100302"'
                        ),
                    }
                ]
            ),
            answers=json.dumps({"partner_integration": "yes", "vas_solution_id": "VASPARTNER1"}),
        )
        self.assertIn("Pass: `no`", copied)
        self.assertIn("Authorize.Net solution id", copied)
        added = self.inventory.check_replacement(
            json.dumps(
                [
                    {
                        "path": "session.js",
                        "excerpt": (
                            "POST /uc/v1/sessions allowedPaymentTypes targetOrigins https://checkout.example "
                            "encryptedRequest encryptedResponse RSA-OAEP-256 solutionId VASOK"
                        ),
                    }
                ]
            ),
            source_files=SIM_FILES,
            answers=json.dumps({"partner_integration": "no"}),
        )
        self.assertIn("Pass: `no`", added)
        self.assertIn("answered no", added)

    def test_enhancements_wait_and_relay_skips_webhooks(self) -> None:
        inv = self.inventory.inventory_anet_integration(SIM_FILES)
        self.assertIn("Enhancements wait until the core move is mapped", inv)
        self.assertNotIn("Payment types beyond", inv)
        extras = self.move.suggest_enhancements(files=SIM_FILES)
        self.assertIn("Enhancement opportunities", extras)
        relay = self.move.suggest_enhancements(product="Relay Response")
        self.assertNotIn("`webhooks`", relay)

    def test_coding_start_and_propose_share_answers(self) -> None:
        omitted = self.migration.get_code_template("uc_session", "node", jwt_form="shared_secret")
        self.assertIn("Coding start refused", omitted)
        self.assertNotIn("```", omitted)
        claimed = self.migration.get_code_template(
            "basic_payment",
            files=UNIDENTIFIED,
            language="javascript",
            jwt_form="shared_secret",
            answers=json.dumps({"product": "SIM"}),
        )
        self.assertIn("Coding start refused", claimed)
        suggest = self.blueprint.suggest_code_changes(
            style="custom",
            auth_mode="shared_secret",
            focus="SIM",
            language="node",
            files=UNIDENTIFIED,
            answers=json.dumps({"product": "SIM", "language": "node", "jwt_form": "shared_secret"}),
        )
        self.assertTrue("Coding start refused" in suggest or "`hosted`" in suggest)
        propose = self.supervised.propose_file_writes(
            proposals=json.dumps([{"path": "src/session.js", "content": "const k = process.env.VAS_SMB_KEY_ID;\n"}]),
            files=UNIDENTIFIED,
            answers=json.dumps({"product": "SIM", "language": "javascript", "jwt_form": "p12"}),
        )
        self.assertIn("Propose writes refused", propose)

    def test_registry_origin_refused_when_answered(self) -> None:
        status, _stored = normalize_origin("https://registry.npmjs.org")
        self.assertEqual(status, "invalid")
        plan = self.inventory.draft_migration_plan(
            files=SIM_FILES, answers=json.dumps({"origin": "https://registry.npmjs.org"})
        )
        self.assertIn("package-registry", plan)
        propose = self.supervised.propose_file_writes(
            proposals=json.dumps([{"path": "src/session.js", "content": "const k = process.env.VAS_SMB_KEY_ID;\n"}]),
            files=SIM_FILES,
            answers=json.dumps({"origin": "https://registry.npmjs.org"}),
        )
        self.assertIn("package-registry", propose)


if __name__ == "__main__":
    unittest.main()

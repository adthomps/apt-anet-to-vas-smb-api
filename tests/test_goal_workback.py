"""Contract tests and negatives for the MCP goal workback close list.

Stdlib unittest. No network, no secrets, no payment send.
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
    MoveToolHandler,
)
from anet_vas_smb_mcp.tools.catalog_endpoint import get_catalog_endpoint  # noqa: E402
from anet_vas_smb_mcp.tools.inventory_tools import _collect_facts  # noqa: E402
from anet_vas_smb_mcp.tools.move_tools import suggest_enhancement_rows  # noqa: E402
from anet_vas_smb_mcp.tools.supervised_tools import SupervisedToolHandler  # noqa: E402
from anet_vas_smb_mcp.utils.destination import destination_conflict  # noqa: E402
from anet_vas_smb_mcp.utils.workstreams import workstream_ids  # noqa: E402

WOO_THIN = json.dumps(
    [
        {
            "path": "wp-content/plugins.php",
            "excerpt": (ROOT / "tests/fixtures/woocommerce_anet/wp-content-plugins.php").read_text(encoding="utf-8"),
        }
    ]
)
ACCEPT_CUSTOMER = json.dumps(
    [
        {
            "path": "src/index.js",
            "excerpt": "getHostedProfilePageRequest customerProfileId https://test.authorize.net/customer/manage",
        }
    ]
)
SHOPIFY_APP = json.dumps(
    [
        {
            "path": "app/routes/webhooks.orders.paid.jsx",
            "excerpt": (
                'import { authenticate } from "../shopify.server";\n'
                "// Authorize.Net gateway configured in Shopify admin.\n"
                'export const action = async ({ request }) => {\n'
                '  const { payload } = await authenticate.webhook(request);\n'
                '  if (payload.transactions?.[0]?.gateway === "authorize_net") return new Response();\n'
                "};\n"
            ),
        },
        {"path": "shopify.app.toml", "excerpt": 'name = "reconcile"\napplication_url = "https://app.example"'},
    ]
)
UNIDENTIFIED = json.dumps(
    [{"path": "src/pay.js", "excerpt": "const login = process.env.ANET_API_LOGIN; // authorize.net client without a product shape"}]
)
SIM_HTML_AMOUNT = json.dumps(
    [
        {
            "path": "public/index.html",
            "excerpt": (
                '<form action="https://test.authorize.net/gateway/transact.dll">'
                '<input type="hidden" name="x_login" value="login">'
                '<input type="hidden" name="x_fp_hash" value="hash">'
                '<input type="hidden" name="x_fp_sequence" value="1">'
                '<input type="hidden" name="x_fp_timestamp" value="2">'
                '<input type="hidden" name="x_amount" value="19.99">'
                "</form>"
            ),
        },
        {
            "path": "src/index.js",
            "excerpt": "fingerprint signs x_fp_hash with the signature key",
        },
        {
            "path": "package-lock.json",
            "excerpt": '{"packages":{"":{"resolved":"https://registry.npmjs.org/left-pad/-/left-pad-1.3.0.tgz"}}}',
        },
    ]
)
AIM_FILES = json.dumps(
    [
        {
            "path": "charge.xml",
            "excerpt": "<createTransactionRequest><transactionType>authCaptureTransaction</transactionType><amount>4.50</amount></createTransactionRequest>",
        }
    ]
)
SIMPLE_FILES = json.dumps(
    [{"path": "button.html", "excerpt": "Authorize.Net Simple Checkout payment button buy now"}]
)
WOO_AND_SIM = json.dumps(
    [
        {
            "path": "wp-content/plugins.php",
            "excerpt": (ROOT / "tests/fixtures/woocommerce_anet/wp-content-plugins.php").read_text(encoding="utf-8"),
        },
        {
            "path": "custom/checkout.html",
            "excerpt": (
                "SIM hosted form fingerprint x_fp_hash x_fp_sequence x_fp_timestamp x_login "
                "posts to https://test.authorize.net/gateway/transact.dll"
            ),
        },
    ]
)
UC_REPLACEMENT = json.dumps(
    [
        {
            "path": "session.js",
            "excerpt": (
                "POST https://apitest.visaacceptance.com/uc/v1/sessions allowedPaymentTypes "
                "targetOrigins https://checkout.example encryptedRequest encryptedResponse RSA-OAEP-256"
            ),
        }
    ]
)


class GoalWorkbackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.inventory = InventoryToolHandler()
        cls.coverage = CoverageToolHandler()
        cls.migration = MigrationToolHandler()
        cls.move = MoveToolHandler()

    def test_unidentified_shapes_do_not_next_call_sim(self) -> None:
        for label, files in (
            ("accept_customer", ACCEPT_CUSTOMER),
            ("woo", WOO_THIN),
            ("shopify", SHOPIFY_APP),
            ("thin", UNIDENTIFIED),
        ):
            with self.subTest(label=label):
                out = self.inventory.inventory_anet_integration(files)
                next_calls = out.split("## Next calls", 1)[-1]
                self.assertNotIn("`map_anet_concept` with `SIM`", next_calls)
                self.assertNotIn("`get_field_map` with `SIM`", next_calls)
                if label == "accept_customer":
                    self.assertIn("Destination id: `tms`", out)
                else:
                    self.assertIn("Destination id: (none)", out)
                self.assertNotIn("Destination id: `unified_checkout`", out)

    def test_questionnaire_triggers_without_inventing_destination(self) -> None:
        for files in (WOO_THIN, UNIDENTIFIED):
            out = self.inventory.inventory_anet_integration(files)
            self.assertIn("`q_intent`", out)
            self.assertIn("user claim, not a code signal", out)
            self.assertIn("Destination id: (none)", out)
        accept_customer = self.inventory.inventory_anet_integration(ACCEPT_CUSTOMER)
        self.assertNotIn("`q_intent`", accept_customer)
        self.assertNotIn("Which Authorize.Net payment integration", accept_customer)
        self.assertIn("`cim_arb_manual_move_ack`", accept_customer)
        self.assertIn("Destination id: `tms`", accept_customer)

    def test_empty_repo_does_not_questionnaire(self) -> None:
        out = self.inventory.inventory_anet_integration(
            json.dumps([{"path": "app.py", "excerpt": "def hello():\n    return 'catalog only'"}])
        )
        self.assertNotIn("`q_intent`", out)

    def test_claim_is_labeled_and_does_not_override_code(self) -> None:
        sim = json.dumps(
            [
                {
                    "path": "public/index.html",
                    "excerpt": (
                        "SIM fingerprint x_fp_hash x_fp_sequence x_fp_timestamp x_login "
                        "https://test.authorize.net/gateway/transact.dll"
                    ),
                }
            ]
        )
        conflict = self.inventory.inventory_anet_integration(sim, answers=json.dumps({"product": "AIM"}))
        self.assertIn("Identification conflict", conflict)
        self.assertIn("Code signal: `SIM`", conflict)
        self.assertIn("user claim, not a code signal", conflict)
        claimed = self.inventory.inventory_anet_integration(
            ACCEPT_CUSTOMER, answers=json.dumps({"q_card_entry": "on an Authorize.Net page"})
        )
        self.assertNotIn("User claim: `SIM`", claimed)
        self.assertNotIn("Detected product: `SIM`", claimed)
        self.assertIn("Claimed card-entry shape: `hosted`", claimed)
        self.assertNotIn("`q_intent`", claimed)
        self.assertIn("Destination id: `tms`", claimed)
        self.assertNotIn("Destination id: `unified_checkout`", claimed)
        self.assertNotIn("pick a destination", claimed.lower().split("## open questions")[0])

    def test_claim_locks_without_destination_pick(self) -> None:
        hosted = self.inventory.draft_migration_plan(
            files=ACCEPT_CUSTOMER, answers=json.dumps({"q_card_entry": "card fields on your page"})
        )
        self.assertIn("TMS REST manage", hosted)
        self.assertIn("Destination id: `tms`", hosted)
        self.assertNotIn("Destination id: `unified_checkout`", hosted)
        self.assertNotIn("which destination", hosted.lower())
        direct = self.inventory.draft_migration_plan(
            files=UNIDENTIFIED, answers=json.dumps({"q_card_entry": "on your server"})
        )
        self.assertIn("rest_api", direct)
        link = self.inventory.draft_migration_plan(
            files=UNIDENTIFIED, answers=json.dumps({"product": "Simple Checkout"})
        )
        self.assertIn("pay_by_link", link)

    def test_html_amount_carried_and_lockfile_origin_refused(self) -> None:
        out = self.inventory.inventory_anet_integration(SIM_HTML_AMOUNT)
        self.assertIn("amount: `19.99`", out)
        self.assertNotIn("`amount`", out.split("## Open questions", 1)[-1])
        self.assertIn("origin: (not shown)", out)
        self.assertIn("`origin`", out)

    def test_accept_tokens_map_to_unified_checkout(self) -> None:
        for token in ("accept_js", "accept_hosted", "Accept.js", "Accept Hosted"):
            mapped = self.migration.map_anet_concept(token)
            self.assertIn("unified_checkout", mapped)
            field = self.coverage.get_field_map(token)
            self.assertIn("unified_checkout", field)

    def test_payment_token_is_not_flex_or_mixed(self) -> None:
        flow = self.coverage.get_integration_flow("payment")
        sample = self.coverage.get_api_sample("payment")
        mapped = self.migration.map_anet_concept("payment")
        self.assertNotIn("flex_token_payment", flow)
        self.assertNotIn("flex_session", sample)
        self.assertIn("payment_sale", sample)
        self.assertIn("Destination id: `rest_api`", mapped)
        self.assertNotIn("sim_dpm_to_uc_flex", mapped)
        self.assertNotIn("flex_token_payment", mapped)
        self.assertEqual(mapped.count("Mapping id:"), 1)

    def test_catalog_rewrites_path_that_disagrees_with_product(self) -> None:
        aim = get_catalog_endpoint("POST /uc/v1/sessions", files=AIM_FILES)
        self.assertIn("/pts/v2/payments", aim)
        self.assertNotIn("POST /uc/v1/sessions", aim.split("##", 1)[0])
        link = get_catalog_endpoint("uc_session", files=SIMPLE_FILES)
        self.assertTrue("pay_by_link" in link or "/ipl/v2/" in link)

    def test_partner_residuals(self) -> None:
        scoring = [
            {
                "path": "public/index.html",
                "excerpt": "SIM fingerprint x_fp_hash x_fp_sequence x_fp_timestamp x_login https://test.authorize.net/gateway/transact.dll",
            },
            {"path": "expected-findings.json", "excerpt": '{"solutionId": "SCORE", "not_present": ["ISV"]}'},
        ]
        facts = _collect_facts(scoring)
        self.assertFalse(facts["partner_shown"])
        self.assertNotIn("partner_onboarding", workstream_ids("SIM", facts, [], {}))
        comment = _collect_facts(
            [
                {
                    "path": "src/index.js",
                    "excerpt": "// ISV partner note\nx_fp_hash x_login",
                }
            ]
        )
        self.assertFalse(comment["partner_shown"])
        nested = _collect_facts(
            [{"path": "config/merchant.json", "excerpt": '{"not_present":["CIM"],"cfg":[{"solutionId":"ABC"}]}'}]
        )
        self.assertTrue(nested["partner_shown"])
        woo = self.inventory.inventory_anet_integration(WOO_THIN)
        self.assertIn("`partner_integration`", woo)

    def test_woocommerce_plus_custom_sim_keeps_checkout(self) -> None:
        plan = self.inventory.draft_migration_plan(files=WOO_AND_SIM)
        self.assertIn("plugin_swap", plan)
        self.assertIn("`checkout`", plan)

    def test_shopify_gateway_name_is_not_plugin_module(self) -> None:
        out = self.inventory.inventory_anet_integration(SHOPIFY_APP)
        self.assertNotIn("plugin_swap", out)
        self.assertIn("`q_intent`", out)
        self.assertIn("Destination id: (none)", out)

    def test_check_replacement_requires_source_files(self) -> None:
        out = self.inventory.check_replacement(UC_REPLACEMENT, product="SIM")
        self.assertIn("Pass: `no`", out)
        self.assertIn("source_files", out)
        leftover = self.inventory.check_replacement(
            json.dumps(
                [
                    {
                        "path": "charge.js",
                        "excerpt": "POST /pts/v2/payments createTransactionRequest https://apitest.authorize.net/xml/v1/request.api",
                    }
                ]
            ),
            product="ANET API",
            source_files=AIM_FILES,
        )
        self.assertIn("Pass: `no`", leftover)

    def test_leftover_sale_type_fails_without_wrapper(self) -> None:
        source = json.dumps(
            [
                {
                    "path": "public/checkout.html",
                    "excerpt": (
                        "SIM fingerprint x_fp_hash x_fp_sequence x_fp_timestamp x_login "
                        "x_amount 19.99 https://test.authorize.net/gateway/transact.dll"
                    ),
                }
            ]
        )
        passing = {
            "path": "session.js",
            "excerpt": (
                "POST https://apitest.visaacceptance.com/uc/v1/sessions "
                "allowedPaymentTypes clientVersion country locale "
                "targetOrigins https://checkout.example amount 19.99 "
                "encryptedRequest encryptedResponse RSA-OAEP-256 "
                "processingInformation.capture true AUTH_CAPTURE "
                "https://checkout.example/receipt https://checkout.example/cancel "
                "There is no dual run."
            ),
        }
        answers = json.dumps(
            {
                "amount": "19.99",
                "origin": "https://checkout.example",
                "receipt_url": "https://checkout.example/receipt",
                "cancel_url": "https://checkout.example/cancel",
                "anet_legacy_refund_path": "yes",
            }
        )
        clean = self.inventory.check_replacement(
            json.dumps([passing]),
            product="SIM",
            source_files=source,
            answers=answers,
        )
        self.assertIn("Pass: `yes`", clean)
        for sale_type in (
            "authCaptureTransaction",
            "authOnlyTransaction",
            "captureOnlyTransaction",
            "priorAuthCaptureTransaction",
        ):
            leftover = dict(passing)
            leftover["excerpt"] = passing["excerpt"] + f" transactionType {sale_type}"
            out = self.inventory.check_replacement(
                json.dumps([leftover]),
                product="SIM",
                source_files=source,
                answers=answers,
            )
            self.assertIn("Pass: `no`", out, sale_type)
            self.assertIn("Remaining Authorize.Net payment path", out)
        for nvp in (
            "x_type=AUTH_CAPTURE",
            'x_type: "AUTH_ONLY"',
            '["x_type", "AUTH_CAPTURE"]',
            '<input type="hidden" name="x_type" value="PRIOR_AUTH_CAPTURE">',
        ):
            leftover = dict(passing)
            leftover["excerpt"] = passing["excerpt"] + " " + nvp
            out = self.inventory.check_replacement(
                json.dumps([leftover]),
                product="SIM",
                source_files=source,
                answers=answers,
            )
            self.assertIn("Pass: `no`", out, nvp)
            self.assertIn("Remaining Authorize.Net payment path", out)

    def test_aim_nvp_sale_type_fails_beside_payments_rest(self) -> None:
        source = json.dumps(
            [
                {
                    "path": "src/request.js",
                    "excerpt": (
                        "AIM x_tran_key x_type AUTH_CAPTURE x_amount 12.50 "
                        "https://secure.authorize.net/gateway/transact.dll"
                    ),
                }
            ]
        )
        passing = {
            "path": "pay.js",
            "excerpt": (
                "POST https://apitest.visaacceptance.com/pts/v2/payments "
                "processingInformation.capture true AUTH_CAPTURE amount 12.50 "
                "encryptedRequest encryptedResponse RSA-OAEP-256 "
                "There is no dual run."
            ),
        }
        answers = json.dumps({"amount": "12.50", "follow_on": "none"})
        clean = self.inventory.check_replacement(
            json.dumps([passing]),
            product="AIM",
            source_files=source,
            answers=answers,
        )
        self.assertIn("Pass: `yes`", clean)
        leftover = dict(passing)
        leftover["excerpt"] = passing["excerpt"] + " x_type=AUTH_CAPTURE"
        out = self.inventory.check_replacement(
            json.dumps([leftover]),
            product="AIM",
            source_files=source,
            answers=answers,
        )
        self.assertIn("Pass: `no`", out)
        self.assertIn("Remaining Authorize.Net payment path", out)

    def test_dpm_nvp_sale_type_fails_beside_unified_checkout(self) -> None:
        source = json.dumps(
            [
                {
                    "path": "public/pay.html",
                    "excerpt": (
                        "Direct Post Method. Card inputs: x_card_num x_exp_date x_card_code. "
                        "x_type AUTH_CAPTURE x_amount 12.50 https://secure.authorize.net/gateway/transact.dll"
                    ),
                }
            ]
        )
        passing = {
            "path": "session.js",
            "excerpt": (
                "POST https://apitest.visaacceptance.com/uc/v1/sessions "
                "allowedPaymentTypes clientVersion country locale "
                "targetOrigins https://checkout.example amount 12.50 "
                "encryptedRequest encryptedResponse RSA-OAEP-256 "
                "processingInformation.capture true AUTH_CAPTURE "
                "https://checkout.example/receipt https://checkout.example/cancel "
                "There is no dual run."
            ),
        }
        answers = json.dumps(
            {
                "amount": "12.50",
                "origin": "https://checkout.example",
                "receipt_url": "https://checkout.example/receipt",
                "cancel_url": "https://checkout.example/cancel",
            }
        )
        clean = self.inventory.check_replacement(
            json.dumps([passing]),
            product="DPM",
            source_files=source,
            answers=answers,
        )
        self.assertIn("Pass: `yes`", clean)
        leftover = dict(passing)
        leftover["excerpt"] = passing["excerpt"] + ' name="x_type" value="AUTH_CAPTURE"'
        out = self.inventory.check_replacement(
            json.dumps([leftover]),
            product="DPM",
            source_files=source,
            answers=answers,
        )
        self.assertIn("Pass: `no`", out)
        self.assertIn("Remaining Authorize.Net payment path", out)

    def test_refund_only_still_fails_with_leftover_nvp_sale(self) -> None:
        source = json.dumps(
            [
                {
                    "path": "src/request.js",
                    "excerpt": (
                        "AIM x_tran_key x_type AUTH_CAPTURE x_amount 12.50 "
                        "https://secure.authorize.net/gateway/transact.dll"
                    ),
                }
            ]
        )
        excerpt = (
            "POST https://apitest.visaacceptance.com/pts/v2/payments "
            "processingInformation.capture true AUTH_CAPTURE amount 12.50 "
            "encryptedRequest encryptedResponse RSA-OAEP-256 "
            "refundTransaction for payments taken before cutover "
            "x_type=AUTH_CAPTURE "
            "There is no dual run."
        )
        out = self.inventory.check_replacement(
            json.dumps([{"path": "pay.js", "excerpt": excerpt}]),
            product="AIM",
            source_files=source,
            answers=json.dumps(
                {"amount": "12.50", "follow_on": "none", "anet_legacy_refund_path": "yes"}
            ),
        )
        self.assertIn("Pass: `no`", out)
        self.assertIn("Remaining Authorize.Net payment path", out)

    def test_accept_hosted_xml_json_sale_type_fails_beside_unified_checkout(self) -> None:
        source = json.dumps(
            [
                {
                    "path": "src/hosted.js",
                    "excerpt": (
                        "getHostedPaymentPageRequest transactionRequest "
                        "transactionType authCaptureTransaction amount 19.99 "
                        "https://apitest.authorize.net/xml/v1/request.api "
                        "https://accept.authorize.net/payment/payment"
                    ),
                }
            ]
        )
        passing = {
            "path": "session.js",
            "excerpt": (
                "POST https://apitest.visaacceptance.com/uc/v1/sessions "
                "allowedPaymentTypes clientVersion country locale "
                "targetOrigins https://checkout.example amount 19.99 "
                "encryptedRequest encryptedResponse RSA-OAEP-256 "
                "processingInformation.capture true AUTH_CAPTURE "
                "https://checkout.example/receipt https://checkout.example/cancel "
                "There is no dual run."
            ),
        }
        answers = json.dumps(
            {
                "amount": "19.99",
                "origin": "https://checkout.example",
                "receipt_url": "https://checkout.example/receipt",
                "cancel_url": "https://checkout.example/cancel",
            }
        )
        clean = self.inventory.check_replacement(
            json.dumps([passing]),
            product="Accept Hosted",
            source_files=source,
            answers=answers,
        )
        self.assertIn("Pass: `yes`", clean)
        for leftover_text in (
            'transactionType: "authCaptureTransaction"',
            "<transactionType>authOnlyTransaction</transactionType>",
            "getHostedPaymentPageRequest",
        ):
            leftover = dict(passing)
            leftover["excerpt"] = passing["excerpt"] + " " + leftover_text
            out = self.inventory.check_replacement(
                json.dumps([leftover]),
                product="Accept Hosted",
                source_files=source,
                answers=answers,
            )
            self.assertIn("Pass: `no`", out, leftover_text)
            self.assertIn("Remaining Authorize.Net payment path", out)

    def test_enhancements_wait_and_skip_layout_and_mle(self) -> None:
        unidentified = self.move.suggest_enhancements(files=UNIDENTIFIED)
        self.assertIn("wait until the core move is mapped", unidentified)
        sim = json.dumps(
            [
                {
                    "path": "public/index.html",
                    "excerpt": "SIM fingerprint x_fp_hash x_fp_sequence x_fp_timestamp x_login https://test.authorize.net/gateway/transact.dll",
                }
            ]
        )
        ids = {row["id"] for row in suggest_enhancement_rows("SIM", [], facts=_collect_facts(json.loads(sim)))}
        self.assertNotIn("checkout_layout", ids)
        self.assertNotIn("mle_day_one", ids)
        silent = {row["id"] for row in suggest_enhancement_rows("Silent Post", [])}
        self.assertNotIn("webhooks", silent)

    def test_scaffold_gates(self) -> None:
        sim = json.dumps(
            [
                {
                    "path": "public/index.html",
                    "excerpt": "SIM fingerprint x_fp_hash x_fp_sequence x_fp_timestamp x_login https://test.authorize.net/gateway/transact.dll",
                },
                {"path": "src/index.js", "excerpt": "signs x_fp_hash"},
            ]
        )
        refused = self.migration.get_code_template("basic_payment", files=sim, language="javascript", jwt_form="shared_secret")
        self.assertIn("Coding start refused", refused)
        self.assertNotIn("```", refused)
        propose = SupervisedToolHandler().propose_file_writes(
            proposals=json.dumps([{"path": "src/session.js", "content": "const k = process.env.VAS_SMB_KEY_ID;\n"}]),
            answers=json.dumps({"language": "javascript", "jwt_form": "p12"}),
        )
        self.assertIn("answers alone", propose)
        secret = SupervisedToolHandler().propose_file_writes(
            proposals=json.dumps(
                [{"path": "src/cfg.js", "content": 'const VAS_SMB_SECRET_KEY = "not-a-real-secret-value";\n'}]
            ),
            answers=json.dumps(
                {
                    "product": "ANET API",
                    "language": "javascript",
                    "jwt_form": "p12",
                    "environment": "sandbox",
                    "partner_integration": "no",
                    "secret_store": "env",
                    "capture": "sale",
                    "bill_to": "no",
                    "follow_on": "none",
                    "currency": "USD",
                    "amount": "4.50",
                }
            ),
            files=AIM_FILES,
        )
        self.assertIn("literal", secret.lower())

    def test_jwt_only_and_destination_surfaces_agree(self) -> None:
        self.assertEqual(destination_conflict("AIM"), [])
        self.assertEqual(destination_conflict("Simple Checkout"), [])
        self.assertEqual(destination_conflict("Accept.js"), [])
        refused = self.inventory.draft_migration_plan(jwt_form="http_signature")
        self.assertIn("JWT only", refused)

    def test_identified_sim_still_maps_sim(self) -> None:
        out = self.inventory.inventory_anet_integration(SIM_HTML_AMOUNT)
        self.assertIn("`map_anet_concept` with `SIM`", out)
        self.assertNotIn("`q_intent`", out)


if __name__ == "__main__":
    unittest.main()

"""Product detection for published-sample shapes.

Stdlib unittest. No network, no secrets. A green run is not sample-demo proof
and not Sandbox proof.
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


def inventory(files: list[dict[str, str]]) -> str:
    return InventoryToolHandler().inventory_anet_integration(json.dumps(files))


class SampleProductDetectionTests(unittest.TestCase):
    def test_absent_card_field_assertion_does_not_turn_sim_into_dpm(self) -> None:
        out = inventory(
            [
                {
                    "path": "public/index.html",
                    "excerpt": (
                        "SIM hosted form. fingerprint x_fp_hash x_fp_sequence x_fp_timestamp "
                        "x_login. Form posts to https://test.authorize.net/gateway/transact.dll"
                    ),
                },
                {
                    "path": "scripts/test-order.mjs",
                    "excerpt": 'assert.equal(names.includes("x_card_num"), false);',
                },
            ]
        )
        self.assertIn("Detected product: `SIM`", out)
        self.assertIn("Unified Checkout", out)
        present = next(line for line in out.splitlines() if line.startswith("Present fields:"))
        self.assertNotIn("x_card_num", present)

    def test_absent_tran_key_assertion_does_not_turn_simple_checkout_into_aim(self) -> None:
        out = inventory(
            [
                {
                    "path": "src/button.js",
                    "excerpt": (
                        'Simple Checkout button. LinkId posts to '
                        "https://scotest.authorize.net/payment/CatalogPayment.aspx"
                    ),
                },
                {
                    "path": "scripts/test-button.mjs",
                    "excerpt": 'assert.equal(html.includes("x_tran_key"), false);',
                },
            ]
        )
        self.assertIn("Detected product: `Simple Checkout`", out)
        self.assertIn("Pay by Link", out)

    def test_server_aim_card_post_is_not_dpm(self) -> None:
        out = inventory(
            [
                {
                    "path": "public/index.html",
                    "excerpt": '<input name="cardNumber" autocomplete="cc-number"> The card goes to this store.',
                },
                {
                    "path": "src/index.js",
                    "excerpt": (
                        'const SANDBOX_GATEWAY = "https://test.authorize.net/gateway/transact.dll";\n'
                        'fields.push(["x_tran_key", env.ANET_TRANSACTION_KEY]);\n'
                        'fields.push(["x_card_num", cardNum]);'
                    ),
                },
            ]
        )
        self.assertIn("Detected product: `AIM`", out)
        self.assertIn("`AIM` moves to REST API", out)
        self.assertNotIn("Detected product: `DPM`", out)

    def test_soap_cim_is_not_aim(self) -> None:
        out = inventory(
            [
                {
                    "path": "AnetSoapClient.php",
                    "excerpt": (
                        "https://apitest.authorize.net/soap/v1/Service.asmx?WSDL "
                        "CreateCustomerProfileTransaction customerProfileId customerPaymentProfileId"
                    ),
                }
            ]
        )
        self.assertNotIn("Detected product: `AIM`", out)
        self.assertNotIn("Detected product: `ANET API`", out)
        self.assertIn("`CIM`", out)
        self.assertIn("SOAP endpoint present", out)

    def test_json_arb_subscription_is_not_anet_api(self) -> None:
        out = inventory(
            [
                {
                    "path": "create_subscription.js",
                    "excerpt": (
                        "ARBCreateSubscriptionRequest customerProfileId "
                        "https://apitest.authorize.net/xml/v1/request.api"
                    ),
                }
            ]
        )
        self.assertIn("Detected product: `ARB`", out)
        self.assertNotIn("Detected product: `ANET API`", out)
        self.assertIn("`ARB`", out)
        self.assertIn("Destination id: `subscriptions`", out)

    def test_json_api_card_page_is_anet_api_not_dpm(self) -> None:
        out = inventory(
            [
                {
                    "path": "public/index.html",
                    "excerpt": '<input name="cardNumber"> cardNumber: form.cardNumber.value',
                },
                {
                    "path": "src/index.js",
                    "excerpt": (
                        "createTransactionRequest creditCard cardNumber "
                        "https://apitest.authorize.net/xml/v1/request.api"
                    ),
                },
            ]
        )
        self.assertIn("Detected product: `ANET API`", out)
        self.assertIn("`ANET API` moves to REST API", out)
        self.assertNotIn("Detected product: `AIM`", out)
        self.assertNotIn("Detected product: `DPM`", out)

    def test_browser_x_card_num_stays_dpm(self) -> None:
        out = inventory(
            [
                {
                    "path": "public/index.html",
                    "excerpt": (
                        'Direct Post. <input name="x_card_num"> fingerprint x_fp_hash '
                        "https://test.authorize.net/gateway/transact.dll"
                    ),
                }
            ]
        )
        self.assertIn("Detected product: `DPM`", out)
        self.assertIn("Unified Checkout", out)

    def test_invoice_wording_is_not_invoicing(self) -> None:
        out = inventory(
            [
                {
                    "path": "src/index.js",
                    "excerpt": (
                        "getHostedProfilePageRequest customerProfileId "
                        "https://test.authorize.net/customer/manage"
                    ),
                },
                {
                    "path": "public/index.html",
                    "excerpt": "Invoice starts with HC. Paid at checkout. Not charged again here.",
                },
                {
                    "path": "expected-findings.json",
                    "excerpt": '{"product_must_not_be": ["Invoicing"]}',
                },
            ]
        )
        self.assertNotIn("Detected product: `Invoicing`", out)
        self.assertIn("`CIM`", out)
        self.assertIn("does not invent those steps", out)

    def test_silent_post_name_in_expectations_is_not_silent_post(self) -> None:
        out = inventory(
            [
                {
                    "path": "src/index.js",
                    "excerpt": (
                        "getHostedProfilePageRequest customerProfileId "
                        "https://test.authorize.net/customer/manage"
                    ),
                },
                {
                    "path": "expected-findings.json",
                    "excerpt": '{"not_present": ["ARB", "Silent Post", "Relay Response"]}',
                },
            ]
        )
        self.assertNotIn("Detected product: `Silent Post`", out)
        self.assertIn("`CIM`", out)

    def test_silent_post_url_field_is_silent_post(self) -> None:
        out = inventory(
            [
                {
                    "path": "notify.php",
                    "excerpt": (
                        "$silent_post_url = 'https://merchant.example/anet/silent-post';\n"
                        "$trans_id = $_POST['x_trans_id'] ?? '';"
                    ),
                }
            ]
        )
        self.assertIn("Detected product: `Silent Post`", out)
        self.assertIn("`Silent Post` moves to Webhooks", out)

    def test_runbook_jwt_wording_does_not_answer_jwt_form(self) -> None:
        out = inventory(
            [
                {
                    "path": "public/index.html",
                    "excerpt": (
                        "SIM hosted form. fingerprint x_fp_hash x_fp_sequence x_fp_timestamp "
                        "x_login. Form posts to https://test.authorize.net/gateway/transact.dll"
                    ),
                },
                {
                    "path": "src/fingerprint.js",
                    "excerpt": "x_fp_hash fingerprint",
                },
                {
                    "path": "RUNBOOK.md",
                    "excerpt": "Use JWT shared secret. Keep hosts separated.",
                },
                {
                    "path": "mcp-replacement-notes.md",
                    "excerpt": "REST shared secret (HTTP Signature) to mint a capture-context JWT.",
                },
            ]
        )
        self.assertIn("Detected product: `SIM`", out)
        self.assertIn("jwt_form: (not shown)", out)
        self.assertIn("The code did not show the form", out)

    def test_code_secret_key_name_shows_shared_secret_jwt_form(self) -> None:
        out = inventory(
            [
                {
                    "path": "src/index.js",
                    "excerpt": (
                        "createTransactionRequest VAS_SMB_SECRET_KEY "
                        "https://apitest.authorize.net/xml/v1/request.api"
                    ),
                }
            ]
        )
        self.assertIn("Detected product: `ANET API`", out)
        self.assertIn("jwt_form: `shared_secret`", out)

    def test_absence_assertion_on_the_same_line_keeps_a_real_aim_signal(self) -> None:
        out = inventory(
            [
                {
                    "path": "src/charge.js",
                    "excerpt": (
                        'assert.equal(html.includes("x_card_num"), false); '
                        "createTransactionRequest"
                    ),
                }
            ]
        )
        self.assertIn("Detected product: `ANET API`", out)
        self.assertIn("`ANET API` moves to REST API", out)

    def test_real_card_field_stays_present_beside_an_absence_assertion(self) -> None:
        out = inventory(
            [
                {
                    "path": "public/index.html",
                    "excerpt": (
                        'Direct Post. <input name="x_card_num"> fingerprint x_fp_hash '
                        "https://test.authorize.net/gateway/transact.dll "
                        'assert.equal(names.includes("x_card_num"), false);'
                    ),
                }
            ]
        )
        self.assertIn("Detected product: `DPM`", out)
        present = next(line for line in out.splitlines() if line.startswith("Present fields:"))
        self.assertIn("x_card_num", present)

    def test_invoice_api_fields_are_not_an_invoicing_move(self) -> None:
        out = inventory(
            [
                {
                    "path": "invoice.js",
                    "excerpt": "createInvoice invoiceNumber sendInvoice /invoicing/",
                }
            ]
        )
        self.assertNotIn("Detected product: `Invoicing`", out)


if __name__ == "__main__":
    unittest.main()

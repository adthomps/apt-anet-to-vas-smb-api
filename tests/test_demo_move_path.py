"""Move-path detection for merchant-like Authorize.Net excerpts.

Stdlib unittest. No network, no secrets, no payment send.
Scorecard files, absent names, test fixtures, and negative assertions are
not merchant payment signals. Folder names are not used.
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
from anet_vas_smb_mcp.tools.inventory_tools import _collect_facts, _open_questions  # noqa: E402
from anet_vas_smb_mcp.utils.ready_answers import normalize_origin  # noqa: E402
from anet_vas_smb_mcp.utils.workstreams import workstream_ids  # noqa: E402

SCORECARD = {
    "path": "expected-findings.json",
    "excerpt": json.dumps(
        {
            "expected": {
                "product": "SIM",
                "not_present": ["CIM", "ARB", "Silent Post", "Relay Response", "ISV plugin"],
            }
        }
    ),
}


def files(*items: dict[str, str]) -> str:
    return json.dumps(list(items))


def inventory(payload: str, answers: dict | None = None) -> str:
    return InventoryToolHandler().inventory_anet_integration(
        payload, answers=json.dumps(answers) if answers else ""
    )


def plan(payload: str, answers: dict | None = None) -> str:
    return InventoryToolHandler().draft_migration_plan(
        files=payload, answers=json.dumps(answers) if answers else ""
    )


def question_ids(payload: str, answers: dict | None = None) -> set[str]:
    parsed = json.loads(payload)
    facts = _collect_facts(parsed)
    from anet_vas_smb_mcp.tools.inventory_tools import (
        _detect_companions,
        _detect_product,
    )

    product, _, _ = _detect_product(facts, "")
    facts["companions"] = _detect_companions(facts, "")
    facts["code_product"] = product
    return {str(item["id"]) for item in _open_questions(product, facts, answers or {})}


class ScorecardAndAbsenceTests(unittest.TestCase):
    def test_silent_post_only_in_not_present_is_not_a_webhook_handler(self) -> None:
        payload = files(
            {
                "path": "src/order.js",
                "excerpt": (
                    'fields.push(["x_fp_hash", fingerprint]);\n'
                    'fields.push(["x_relay_response", "FALSE"]);\n'
                    'form.action = "https://test.authorize.net/gateway/transact.dll";\n'
                    "x_login x_fp_sequence x_fp_timestamp"
                ),
            },
            {
                "path": "public/index.html",
                "excerpt": (
                    "SIM hosted form. fingerprint x_fp_hash x_fp_sequence x_fp_timestamp "
                    "x_login. Form posts to https://test.authorize.net/gateway/transact.dll"
                ),
            },
            SCORECARD,
        )
        parsed = json.loads(payload)
        facts = _collect_facts(parsed)
        from anet_vas_smb_mcp.tools.inventory_tools import _detect_product

        product, _, _ = _detect_product(facts, "")
        self.assertEqual(product, "SIM")
        self.assertNotIn("webhooks", workstream_ids(product, facts, []))
        asked = question_ids(payload, {"jwt_form": "shared_secret"})
        self.assertNotIn("webhook_url", asked)
        out = plan(payload, {"jwt_form": "shared_secret"})
        self.assertNotIn("`webhooks`", out)
        self.assertNotIn("Silent Post, Authorize.Net webhook, or relay handler", out)
        self.assertNotIn("expected-findings.json", out.split("## Workstreams", 1)[-1])

    def test_real_silent_post_handler_still_makes_a_webhooks_workstream(self) -> None:
        payload = files(
            {
                "path": "notify.php",
                "excerpt": (
                    "$silent_post_url = 'https://checkout.example-shop.com/anet/silent-post';\n"
                    "$code = $_POST['x_response_code'] ?? '';\n"
                    "$hash = $_POST['x_SHA2_Hash'] ?? '';"
                ),
            },
            SCORECARD,
        )
        parsed = json.loads(payload)
        facts = _collect_facts(parsed)
        from anet_vas_smb_mcp.tools.inventory_tools import _detect_product

        product, _, _ = _detect_product(facts, "")
        self.assertEqual(product, "Silent Post")
        self.assertIn("webhooks", workstream_ids(product, facts, []))

    def test_docs_only_silent_post_name_is_not_a_handler(self) -> None:
        payload = files(
            {
                "path": "public/index.html",
                "excerpt": (
                    "SIM hosted form. fingerprint x_fp_hash x_fp_sequence x_fp_timestamp "
                    "x_login. Form posts to https://test.authorize.net/gateway/transact.dll"
                ),
            },
            {"path": "README.md", "excerpt": "Silent Post is not used. Relay Response is off."},
        )
        parsed = json.loads(payload)
        facts = _collect_facts(parsed)
        from anet_vas_smb_mcp.tools.inventory_tools import _detect_product

        product, _, _ = _detect_product(facts, "")
        self.assertNotIn("webhooks", workstream_ids(product, facts, []))


class SimpleCheckoutMovePathTests(unittest.TestCase):
    def test_scotest_host_is_sandbox_and_button_shape_is_shown(self) -> None:
        payload = files(
            {
                "path": "src/button.js",
                "excerpt": (
                    'export const SANDBOX_BUTTON_ACTION = '
                    '"https://scotest.authorize.net/payment/CatalogPayment.aspx";\n'
                    'return `<form name="PrePage" method="post" action="${SANDBOX_BUTTON_ACTION}">'
                    '<input type="hidden" name="LinkId" value="${linkId}">'
                    '<button type="submit">Buy Now!</button></form>`;'
                ),
            },
            {
                "path": "public/index.html",
                "excerpt": "Simple Checkout button. Buy Now! posts a Link ID only.",
            },
            SCORECARD,
        )
        facts = _collect_facts(json.loads(payload))
        self.assertEqual(facts["environment"], "sandbox")
        self.assertEqual(facts["link_shape"], "button")
        asked = question_ids(payload)
        self.assertNotIn("environment", asked)
        self.assertNotIn("link_shape", asked)
        out = inventory(payload)
        self.assertIn("Detected product: `Simple Checkout`", out)
        self.assertIn("environment: `sandbox`", out)

    def test_payment_link_shape_is_shown(self) -> None:
        payload = files(
            {
                "path": "src/link.js",
                "excerpt": (
                    'export const SANDBOX_PAYMENT_PAGE = '
                    '"https://scotest.authorize.net/payment/CatalogPayment.aspx";\n'
                    "url.searchParams.set('LinkId', linkId);\n"
                    'return `<a href="${href}" target="_blank">Pay the store</a>`;'
                ),
            },
            {"path": "public/index.html", "excerpt": "Simple Checkout link. Payment link for this item."},
        )
        facts = _collect_facts(json.loads(payload))
        self.assertEqual(facts["link_shape"], "link")
        self.assertNotIn("link_shape", question_ids(payload))

    def test_qr_shape_is_shown(self) -> None:
        payload = files(
            {
                "path": "src/link.js",
                "excerpt": (
                    'export const SANDBOX_PAYMENT_PAGE = '
                    '"https://scotest.authorize.net/payment/CatalogPayment.aspx";\n'
                    "url.searchParams.set('LinkId', linkId);"
                ),
            },
            {
                "path": "public/index.html",
                "excerpt": (
                    "Simple Checkout QR code. Scan to pay. "
                    '<img id="qr" alt="QR code for the payment page">'
                    "<p>Scan with a phone camera to pay.</p>"
                ),
            },
        )
        facts = _collect_facts(json.loads(payload))
        self.assertEqual(facts["environment"], "sandbox")
        self.assertEqual(facts["link_shape"], "qr")
        self.assertNotIn("link_shape", question_ids(payload))

    def test_negative_tran_key_assertion_does_not_create_server_charge(self) -> None:
        payload = files(
            {
                "path": "src/button.js",
                "excerpt": (
                    "Simple Checkout button. Buy Now form posts LinkId to "
                    "https://scotest.authorize.net/payment/CatalogPayment.aspx"
                ),
            },
            {
                "path": "scripts/test-button.mjs",
                "excerpt": 'assert.equal(html.includes("x_tran_key"), false);',
            },
            SCORECARD,
        )
        parsed = json.loads(payload)
        facts = _collect_facts(parsed)
        from anet_vas_smb_mcp.tools.inventory_tools import _detect_product

        product, _, _ = _detect_product(facts, "")
        self.assertEqual(product, "Simple Checkout")
        self.assertNotIn("server_charge", workstream_ids(product, facts, []))
        out = plan(payload, {"jwt_form": "shared_secret"})
        self.assertNotIn("`server_charge`", out)
        self.assertNotIn("scripts/test-button.mjs", out.split("## Workstreams", 1)[-1])


class FixtureOriginTests(unittest.TestCase):
    def test_test_fixture_origin_and_cancel_are_not_carried(self) -> None:
        payload = files(
            {
                "path": "public/index.html",
                "excerpt": (
                    'Direct Post. <input name="x_card_num"> fingerprint x_fp_hash '
                    "https://test.authorize.net/gateway/transact.dll"
                ),
            },
            {
                "path": "src/index.js",
                "excerpt": (
                    "const origin = new URL(request.url).origin;\n"
                    "cancelUrl: `${origin}/cancelled`"
                ),
            },
            {
                "path": "scripts/test-order.mjs",
                "excerpt": (
                    'returnToStore: { method: "POST", url: "https://store.example/receipt", '
                    'cancelUrl: "https://store.example/cancelled" }'
                ),
            },
        )
        facts = _collect_facts(json.loads(payload))
        self.assertEqual(facts["origin"], "")
        self.assertEqual(facts["cancel_url"], "")
        asked = question_ids(payload, {"jwt_form": "shared_secret"})
        self.assertIn("origin", asked)
        out = inventory(payload)
        self.assertIn("origin: (not shown)", out)
        self.assertIn("cancel URL: (not shown)", out)

    def test_test_request_host_local_is_not_the_merchant_origin(self) -> None:
        payload = files(
            {
                "path": "src/index.js",
                "excerpt": (
                    "getHostedPaymentPageRequest\n"
                    'const SANDBOX_PAYMENT_FORM = "https://test.authorize.net/payment/payment";\n'
                    "const origin = new URL(request.url).origin;"
                ),
            },
            {
                "path": "scripts/test-order.mjs",
                "excerpt": 'worker.fetch(new Request("https://local/api/hosted-token", { method: "POST" }), env);',
            },
        )
        facts = _collect_facts(json.loads(payload))
        self.assertEqual(facts["origin"], "")
        self.assertIn("origin", question_ids(payload, {"jwt_form": "shared_secret"}))
        self.assertEqual(normalize_origin("https://local")[0], "invalid")
        self.assertEqual(normalize_origin("https://localhost")[0], "ok")

    def test_live_https_origin_is_still_carried(self) -> None:
        payload = files(
            {
                "path": "src/index.js",
                "excerpt": (
                    "SIM fingerprint x_fp_hash x_fp_sequence x_fp_timestamp x_login "
                    "https://test.authorize.net/gateway/transact.dll "
                    'const origin = "https://checkout.merchant-shop.com";'
                ),
            }
        )
        facts = _collect_facts(json.loads(payload))
        self.assertEqual(facts["origin"], "https://checkout.merchant-shop.com")


class AcceptCustomerQuestionsTests(unittest.TestCase):
    def test_named_accept_customer_asks_product_and_cim_ack_not_questionnaire(self) -> None:
        payload = files(
            {
                "path": "src/index.js",
                "excerpt": (
                    "getHostedProfilePageRequest customerProfileId "
                    "https://test.authorize.net/customer/manage"
                ),
            },
            {
                "path": "expected-findings.json",
                "excerpt": '{"expected": {"product": null, "not_present": ["Silent Post", "Invoicing"]}}',
            },
        )
        out = inventory(payload, {"jwt_form": "shared_secret"})
        self.assertIn("Detected product: `Accept Customer`", out)
        self.assertIn("Destination id: `tms`", out)
        self.assertNotIn("Which Authorize.Net payment integration", out)
        self.assertIn("`cim_arb_manual_move_ack`", out)
        self.assertNotIn("`q_intent`", out)
        self.assertNotIn("`q_card_entry`", out)
        self.assertNotIn("`q_product_names`", out)
        self.assertNotIn("`q_plugin_or_custom`", out)
        self.assertNotIn("`q_platform`", out)
        self.assertNotIn("`q_saved_cards`", out)
        self.assertNotIn("Detected product: `SIM`", out)
        self.assertNotIn("`webhooks`", out)
        planned = plan(payload, {"jwt_form": "shared_secret"})
        self.assertIn("TMS REST manage", planned)
        self.assertIn("Destination id: `tms`", planned)
        self.assertNotIn("Destination id: `unified_checkout`", planned)
        self.assertNotIn("`q_intent`", planned)


if __name__ == "__main__":
    unittest.main()

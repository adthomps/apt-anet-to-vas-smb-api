"""Shared facts, Simple Checkout shape, Flex refuse, and mixed trees.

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

from anet_vas_smb_mcp.tools import CoverageToolHandler, InventoryToolHandler  # noqa: E402
from anet_vas_smb_mcp.tools.catalog_endpoint import get_catalog_endpoint  # noqa: E402
from anet_vas_smb_mcp.tools.inventory_tools import _collect_facts  # noqa: E402


def files(*items: dict[str, str]) -> str:
    return json.dumps(list(items))


SIM_DYNAMIC = files(
    {
        "path": "public/store.js",
        "excerpt": 'if (!items.length) return { empty: true, items: [], amount: "0.00" };',
    },
    {
        "path": "src/order.js",
        "excerpt": (
            'const fields = [["x_amount", order.amount]];\n'
            'country: "US",\n'
            "amount: order.amount,\n"
            'x_fp_hash x_fp_sequence x_fp_timestamp x_login x_currency_code "USD"\n'
            'form.action = "https://test.authorize.net/gateway/transact.dll";'
        ),
    },
    {
        "path": "public/checkout.html",
        "excerpt": '<html lang="en"><p>Checkout</p></html>',
    },
)

SIMPLE_BUTTON = files(
    {
        "path": "public/store.css",
        "excerpt": '.qr { text-align: center; }\nform[name="PrePage"] { display: inline-block; }',
    },
    {
        "path": "src/button.js",
        "excerpt": (
            'export const SANDBOX_BUTTON_ACTION = "https://scotest.authorize.net/payment/CatalogPayment.aspx";\n'
            'return `<form name="PrePage" method="post"><button>Buy Now!</button></form>`;'
        ),
    },
)

SIMPLE_LINK = files(
    {
        "path": "public/store.css",
        "excerpt": '.qr { text-align: center; }\nform[name="PrePage"] { display: inline-block; }',
    },
    {
        "path": "src/link.js",
        "excerpt": (
            'export const SANDBOX_PAYMENT_PAGE = "https://scotest.authorize.net/payment/CatalogPayment.aspx";\n'
            'return `<a href="${href}" target="_blank">Pay Harbor and Co.</a>`;'
        ),
    },
    {"path": "public/index.html", "excerpt": "Simple Checkout payment link."},
)

MIXED = files(
    {
        "path": "sim/order.js",
        "excerpt": (
            "x_fp_hash x_fp_sequence x_fp_timestamp x_login "
            'form.action = "https://test.authorize.net/gateway/transact.dll";'
        ),
    },
    {
        "path": "acceptjs/pay.js",
        "excerpt": "Accept.js Accept.dispatchData opaqueData cardNumber",
    },
)


class SharedFactsTests(unittest.TestCase):
    def test_empty_cart_zero_is_not_the_order_amount(self) -> None:
        facts = _collect_facts(json.loads(SIM_DYNAMIC))
        self.assertNotEqual(facts.get("amount"), "0.00")
        self.assertEqual(facts.get("amount_mode"), "dynamic")
        inventory = InventoryToolHandler().inventory_anet_integration(SIM_DYNAMIC)
        self.assertIn("amount: dynamic", inventory)
        self.assertNotIn("amount: 0.00", inventory)
        plan = InventoryToolHandler().draft_migration_plan(files=SIM_DYNAMIC)
        self.assertIn("Amount: dynamic", plan)
        self.assertNotIn("Amount: 0.00", plan)
        catalog = get_catalog_endpoint("POST /uc/v1/sessions", files=SIM_DYNAMIC)
        self.assertNotIn("`0.00`", catalog)
        self.assertIn("country", catalog)
        self.assertIn("`US`", catalog)

    def test_html_lang_is_not_a_locale_tag(self) -> None:
        facts = _collect_facts(json.loads(SIM_DYNAMIC))
        self.assertFalse(facts.get("locale"))
        inventory = InventoryToolHandler().inventory_anet_integration(SIM_DYNAMIC)
        self.assertIn("`locale`", inventory)
        catalog = get_catalog_endpoint("POST /uc/v1/sessions", files=SIM_DYNAMIC)
        self.assertIn("locale", catalog.lower())
        self.assertNotIn("from inventory` `en`", catalog)

    def test_simple_checkout_button_ignores_shared_css(self) -> None:
        facts = _collect_facts(json.loads(SIMPLE_BUTTON))
        self.assertEqual(facts.get("link_shape"), "button")
        inventory = InventoryToolHandler().inventory_anet_integration(SIMPLE_BUTTON)
        self.assertNotIn("`link_shape`", inventory)
        brand = files(
            {
                "path": "public/index.html",
                "excerpt": '<a class="brand" href="/">Shop</a> Simple Checkout button. Buy Now!',
            },
            {
                "path": "src/button.js",
                "excerpt": 'return `<form name="PrePage" method="post"><button>Buy Now!</button></form>`;',
            },
        )
        self.assertEqual(_collect_facts(json.loads(brand)).get("link_shape"), "button")

    def test_simple_checkout_link_ignores_shared_css(self) -> None:
        facts = _collect_facts(json.loads(SIMPLE_LINK))
        self.assertEqual(facts.get("link_shape"), "link")
        live_link = files(
            {
                "path": "public/store.css",
                "excerpt": '.qr { text-align: center; }\nform[name="PrePage"] { display: inline-block; }',
            },
            {
                "path": "src/link.js",
                "excerpt": (
                    'export const SANDBOX_PAYMENT_PAGE = "https://scotest.authorize.net/payment/CatalogPayment.aspx";\n'
                    'url.searchParams.set("LinkId", linkId);\n'
                    'return `<a href="${href}" target="_blank" rel="noopener">Pay Harbor and Co.</a>`;'
                ),
            },
        )
        self.assertEqual(_collect_facts(json.loads(live_link)).get("link_shape"), "link")
        inventory = InventoryToolHandler().inventory_anet_integration(SIMPLE_LINK)
        self.assertNotIn("`link_shape`", inventory)

    def test_flex_flow_refused_on_unified_checkout_lock(self) -> None:
        flow = CoverageToolHandler().get_integration_flow("flex", "sandbox", files=SIM_DYNAMIC)
        self.assertIn("Flow refused", flow)
        self.assertIn("Unified Checkout", flow)
        self.assertNotIn("flex_token_payment", flow)

    def test_array_x_type_auth_capture_is_carried(self) -> None:
        aim = files(
            {
                "path": "src/request.js",
                "excerpt": (
                    'const fields = [["x_type", "AUTH_CAPTURE"], ["x_amount", order.amount]];\n'
                    "x_tran_key transact.dll"
                ),
            },
            {"path": "public/checkout.html", "excerpt": "<form>AIM checkout</form>"},
            {"path": "src/index.js", "excerpt": "app.post('/api/charge')"},
        )
        facts = _collect_facts(json.loads(aim))
        self.assertEqual(facts.get("x_type"), "AUTH_CAPTURE")
        inventory = InventoryToolHandler().inventory_anet_integration(aim)
        self.assertIn("AUTH_CAPTURE", inventory)
        self.assertNotIn("`capture`", inventory)

    def test_customer_email_object_counts_as_shown(self) -> None:
        hosted = files(
            {
                "path": "src/request.js",
                "excerpt": (
                    "getHostedPaymentPageRequest customer: { type: \"business\", email: customer.email }"
                ),
            }
        )
        facts = _collect_facts(json.loads(hosted))
        self.assertTrue(facts.get("email_shown"))

    def test_simple_checkout_and_accept_customer_scans_can_complete(self) -> None:
        button = files(
            {"path": "public/index.html", "excerpt": "Simple Checkout Buy Now"},
            {
                "path": "src/index.js",
                "excerpt": (
                    'export const SANDBOX_BUTTON_ACTION = "https://scotest.authorize.net/payment/CatalogPayment.aspx";'
                ),
            },
        )
        self.assertTrue(_collect_facts(json.loads(button)).get("scan_complete"))
        customer = files(
            {"path": "public/index.html", "excerpt": "Manage saved cards"},
            {
                "path": "src/index.js",
                "excerpt": "getHostedProfilePageRequest customerProfileId https://test.authorize.net/customer/manage",
            },
        )
        self.assertTrue(_collect_facts(json.loads(customer)).get("scan_complete"))

    def test_mixed_tree_does_not_pick_one_product(self) -> None:
        inventory = InventoryToolHandler().inventory_anet_integration(MIXED)
        self.assertIn("Mixed tree", inventory)
        self.assertIn("SIM", inventory)
        self.assertIn("Accept.js", inventory)
        self.assertIn("Suggested sources", inventory)
        self.assertIn("`sim`", inventory)
        self.assertIn("`acceptjs`", inventory)
        plan = InventoryToolHandler().draft_migration_plan(files=MIXED)
        self.assertIn("Mixed tree", plan)
        catalog = get_catalog_endpoint("POST /uc/v1/sessions", files=MIXED)
        self.assertIn("Mixed tree", catalog)


if __name__ == "__main__":
    unittest.main()

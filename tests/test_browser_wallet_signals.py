"""Browser wallet signals name the wallets companion. Guidance only; no payment."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from anet_vas_smb_mcp.tools.inventory_tools import InventoryToolHandler  # noqa: E402
from anet_vas_smb_mcp.tools.move_tools import MoveToolHandler, suggest_enhancement_rows  # noqa: E402
from anet_vas_smb_mcp.utils.catalog import load_guidance_catalog  # noqa: E402

ACCEPTJS_BROWSER_WALLETS = json.dumps(
    [
        {
            "path": "public/checkout.html",
            "excerpt": (
                '<script src="https://jstest.authorize.net/v1/Accept.js"></script>\n'
                "<script>\n"
                "if (window.ApplePaySession && ApplePaySession.canMakePayments()) {\n"
                "  const session = new ApplePaySession(3, {});\n"
                "}\n"
                "const paymentsClient = new google.payments.api.PaymentsClient({environment: 'TEST'});\n"
                "Accept.dispatchData({authData:{clientKey:'PLACEHOLDER', apiLoginID:'PLACEHOLDER'}, "
                "cardData:{cardNumber:'', month:'', year:'', cardCode:''}}, function(){});\n"
                "</script>"
            ),
        }
    ]
)

ACCEPT_HOSTED_BROWSER_WALLETS = json.dumps(
    [
        {
            "path": "public/hosted.html",
            "excerpt": (
                "getHostedPaymentPageRequest hostedPaymentSettings "
                "if (window.ApplePaySession) { new ApplePaySession(3, {}); } "
                "new google.payments.api.PaymentsClient({environment:'TEST'});"
            ),
        }
    ]
)

DIRECT_API_BROWSER_WALLET = json.dumps(
    [
        {
            "path": "src/charge.js",
            "excerpt": (
                "createTransactionRequest merchantAuthentication "
                "if (window.ApplePaySession) { new ApplePaySession(3, {}); }"
            ),
        }
    ]
)

ACCEPTJS_CARD_ONLY = json.dumps(
    [
        {
            "path": "public/checkout.html",
            "excerpt": (
                '<script src="https://jstest.authorize.net/v1/Accept.js"></script>\n'
                "Accept.dispatchData({authData:{clientKey:'PLACEHOLDER', apiLoginID:'PLACEHOLDER'}, "
                "cardData:{cardNumber:'', month:'', year:'', cardCode:''}}, function(){});"
            ),
        }
    ]
)

def _companions_section(text: str) -> str:
    start = text.find("## Detected companions")
    if start < 0:
        return ""
    rest = text[start:]
    nxt = rest.find("\n## ", 1)
    return rest if nxt < 0 else rest[:nxt]


DOCS_ONLY_BROWSER_WALLETS = json.dumps(
    [
        {
            "path": "README.md",
            "excerpt": "This page uses ApplePaySession and google.payments.api beside Accept.js.",
        },
        {
            "path": "public/checkout.html",
            "excerpt": (
                '<script src="https://jstest.authorize.net/v1/Accept.js"></script>\n'
                "Accept.dispatchData({authData:{clientKey:'PLACEHOLDER', apiLoginID:'PLACEHOLDER'}, "
                "cardData:{cardNumber:'', month:'', year:'', cardCode:''}}, function(){});"
            ),
        },
    ]
)


class BrowserWalletSignalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        load_guidance_catalog.cache_clear()
        cls.inventory = InventoryToolHandler()
        cls.move = MoveToolHandler()

    def test_catalog_lists_browser_wallet_signals(self) -> None:
        detection = load_guidance_catalog().get("companion_detection") or {}
        wallets = next(row for row in detection.get("companions") or [] if row.get("id") == "wallets")
        signals = wallets.get("signals") or []
        self.assertIn("ApplePaySession", signals)
        self.assertIn("google.payments.api", signals)
        self.assertIn("COMMON.APPLE.INAPP.PAYMENT", signals)
        self.assertIn("COMMON.GOOGLE.INAPP.PAYMENT", signals)

    def test_acceptjs_browser_wallets_name_companion_and_keep_uc_lock(self) -> None:
        out = self.inventory.inventory_anet_integration(ACCEPTJS_BROWSER_WALLETS)
        self.assertIn("Detected product: `Accept.js`", out)
        self.assertIn("Destination id: `unified_checkout`", out)
        companions = _companions_section(out)
        self.assertIn("`wallets`", companions)
        self.assertIn("ApplePaySession", companions)
        self.assertIn("google.payments.api", companions)
        self.assertIn("follows the current integration", companions)
        self.assertIn("Current integration: `Accept.js`", companions)
        self.assertIn("`add_payment_types`", out)
        self.assertNotIn("APPLEPAY", out)
        self.assertNotIn("GOOGLEPAY", out)
        enhancements = self.move.suggest_enhancements(files=ACCEPTJS_BROWSER_WALLETS)
        self.assertNotIn("Apple Pay, Google Pay, and Click to Pay", enhancements)
        self.assertNotIn("wallets_in_uc", enhancements)
        ids = {row["id"] for row in suggest_enhancement_rows("Accept.js", [{"id": "wallets"}])}
        self.assertNotIn("wallets_in_uc", ids)

    def test_accept_hosted_browser_wallets_keep_uc_lock(self) -> None:
        out = self.inventory.inventory_anet_integration(ACCEPT_HOSTED_BROWSER_WALLETS)
        self.assertIn("Detected product: `Accept Hosted`", out)
        self.assertIn("Destination id: `unified_checkout`", out)
        companions = _companions_section(out)
        self.assertIn("`wallets`", companions)
        self.assertIn("Current integration: `Accept Hosted`", companions)
        self.assertIn("`add_payment_types`", out)

    def test_direct_api_browser_wallet_keeps_rest_lock(self) -> None:
        out = self.inventory.inventory_anet_integration(DIRECT_API_BROWSER_WALLET)
        self.assertIn("Detected product: `ANET API`", out)
        self.assertIn("Destination id: `rest_api`", out)
        companions = _companions_section(out)
        self.assertIn("`wallets`", companions)
        self.assertIn("ApplePaySession", companions)
        self.assertIn("Current integration: `ANET API`", companions)
        self.assertNotIn("Destination id: `unified_checkout`", out)

    def test_card_only_acceptjs_does_not_invent_wallets(self) -> None:
        out = self.inventory.inventory_anet_integration(ACCEPTJS_CARD_ONLY)
        self.assertIn("Detected product: `Accept.js`", out)
        self.assertIn("Destination id: `unified_checkout`", out)
        self.assertNotIn("`wallets`", _companions_section(out))
        self.assertIn("`add_payment_types`", out)

    def test_docs_only_browser_wallet_text_is_not_a_companion(self) -> None:
        out = self.inventory.inventory_anet_integration(DOCS_ONLY_BROWSER_WALLETS)
        self.assertIn("Detected product: `Accept.js`", out)
        self.assertNotIn("`wallets`", _companions_section(out))

    def test_inapp_descriptor_still_names_wallets(self) -> None:
        files = json.dumps(
            [
                {
                    "path": "charge.json",
                    "excerpt": "createTransactionRequest COMMON.APPLE.INAPP.PAYMENT",
                }
            ]
        )
        out = self.inventory.inventory_anet_integration(files)
        companions = _companions_section(out)
        self.assertIn("`wallets`", companions)
        self.assertIn("COMMON.APPLE.INAPP.PAYMENT", companions)
        self.assertIn("follows the current integration", companions)

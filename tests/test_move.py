"""Move-level tests: target resolution, platform swaps, package fit, enhancements,
discovery report audiences, and the legacy Authorize.Net refund path.

Stdlib unittest. No network, no secrets.
"""

from __future__ import annotations

import asyncio
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
FIXTURES = ROOT / "tests" / "fixtures"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from anet_vas_smb_mcp.server import mcp  # noqa: E402
from anet_vas_smb_mcp.tools import (  # noqa: E402
    InventoryToolHandler,
    MoveToolHandler,
    SupervisedToolHandler,
)
from anet_vas_smb_mcp.utils.catalog import load_move_catalog  # noqa: E402
from anet_vas_smb_mcp.utils.target import (  # noqa: E402
    TARGET_QUESTION,
    needs_target_reply,
    normalize_source,
    resolve_target,
    roots_to_paths,
)


def gather(name: str) -> str:
    files, meta = SupervisedToolHandler().collect_excerpts(str(FIXTURES / name))
    assert not meta.get("error"), files
    return files


class TargetResolutionTests(unittest.TestCase):
    def run_async(self, coro):
        return asyncio.run(coro)

    def test_explicit_source_wins(self) -> None:
        res = self.run_async(resolve_target("acme/shop"))
        self.assertEqual(res.source, "https://github.com/acme/shop")
        self.assertEqual(res.how, "argument")

    def test_no_source_no_client_features_asks(self) -> None:
        res = self.run_async(resolve_target(""))
        self.assertFalse(res.resolved)
        self.assertEqual(res.question, TARGET_QUESTION)
        reply = needs_target_reply(res, "gather_anet_excerpts")
        self.assertIn("needs_target", reply)
        self.assertIn("nothing was scanned", reply)

    def test_single_root_without_elicitation_asks_to_confirm(self) -> None:
        async def roots():
            return ["/work/shop"]

        res = self.run_async(resolve_target("", roots_provider=roots))
        self.assertFalse(res.resolved)
        self.assertIn("/work/shop", res.question)

    def test_elicitation_answer_is_used(self) -> None:
        async def roots():
            return ["/a", "/b"]

        seen = {}

        async def elicit(message, candidates):
            seen["message"] = message
            return "/b"

        res = self.run_async(resolve_target("", roots_provider=roots, elicitor=elicit))
        self.assertEqual(res.source, "/b")
        self.assertEqual(res.how, "elicitation")
        self.assertIn("/a", seen["message"])

    def test_declined_elicitation_falls_back_to_question(self) -> None:
        async def elicit(message, candidates):
            return None

        res = self.run_async(resolve_target("", elicitor=elicit))
        self.assertFalse(res.resolved)

    def test_normalize_source(self) -> None:
        self.assertEqual(normalize_source("file:///C:/Users/me/shop"), "C:/Users/me/shop")
        self.assertEqual(normalize_source("github.com/acme/shop"), "https://github.com/acme/shop")
        self.assertEqual(normalize_source("C:\\shop"), "C:\\shop")
        self.assertEqual(normalize_source("./shop"), "./shop")
        self.assertEqual(roots_to_paths(["file:///home/me/shop"]), ["/home/me/shop"])

    def test_gather_tool_without_source_does_not_scan(self) -> None:
        async def call():
            result = await mcp.call_tool("gather_anet_excerpts", {})
            return result

        result = self.run_async(call())
        if hasattr(result, "content"):
            text = json.dumps([getattr(item, "text", "") for item in (result.content or [])])
        else:
            text = json.dumps([getattr(item, "text", "") for item in result[0]] if isinstance(result, tuple) else str(result))
        self.assertIn("needs_target", text)


class MoveCatalogTests(unittest.TestCase):
    def test_package_matches_confirmed_list(self) -> None:
        ids = {row["id"] for row in load_move_catalog()["vas_smb_package"]["capabilities"]}
        for needed in (
            "virtual_terminal",
            "reports",
            "search",
            "rest_api",
            "unified_checkout",
            "flex",
            "tms",
            "subscriptions",
            "pay_by_link",
            "fme",
            "payer_authentication",
            "webhooks",
            "mle",
        ):
            self.assertIn(needed, ids)

    def test_platform_rows(self) -> None:
        rows = {row["id"]: row for row in load_move_catalog()["platforms"]["rows"]}
        for pid in ("adobe_commerce", "opencart", "prestashop", "shopify", "woocommerce", "netsuite"):
            self.assertEqual(rows[pid]["status"], "available")
            self.assertTrue(rows[pid]["url"].startswith("https://"))
        for pid in ("quickbooks", "sage"):
            self.assertEqual(rows[pid]["status"], "coming_soon")

    def test_move_wording(self) -> None:
        self.assertIn("Say move, not migration", load_move_catalog()["wording"])


class InventoryMoveSectionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.inventory = InventoryToolHandler()
        self.move = MoveToolHandler()

    def test_python_sdk_is_anet_api(self) -> None:
        out = self.inventory.inventory_anet_integration(gather("aim_python_sdk"))
        self.assertIn("Detected product: `ANET API`", out)
        self.assertIn("`ANET API` moves to REST API", out)
        self.assertIn("refunded, voided, or captured on Authorize.Net", out)

    def test_acceptjs_with_cim(self) -> None:
        out = self.inventory.inventory_anet_integration(gather("acceptjs_cim"))
        self.assertIn("Detected product: `Accept.js`", out)
        self.assertIn("`CIM` moves to TMS", out)
        self.assertIn("official PCI-compliant data transfer", out)
        extras = self.move.suggest_enhancements(files=gather("acceptjs_cim"))
        self.assertIn("Network tokens through TMS", extras)
        self.assertIn("Enhancements wait until the core move is mapped", out)

    def test_woocommerce_plugin_swap(self) -> None:
        out = self.inventory.inventory_anet_integration(gather("woocommerce_anet"))
        self.assertIn("WooCommerce", out)
        self.assertIn("plugin swap", out)
        self.assertIn("https://wordpress.org/plugins/visa-acceptance-solutions-smb/", out)

    def test_paypal_follows_current_integration_in_package(self) -> None:
        out = self.move.suggest_enhancements(product="AIM", companions="CIM")
        self.assertIn("Network tokens", out)
        from anet_vas_smb_mcp.tools.move_tools import package_fit

        fit = {row["item"]: row for row in package_fit("AIM", [{"id": "PayPal"}])}
        self.assertEqual(fit["PayPal"]["status"], "in_package")
        self.assertEqual(fit["PayPal"]["capabilities"], ["Unified Checkout", "REST API"])
        hosted = {row["item"]: row for row in package_fit("SIM", [{"id": "PayPal"}])}
        self.assertEqual(hosted["PayPal"]["status"], "in_package")
        self.assertEqual(
            load_move_catalog()["vas_smb_package"]["product_fit"]["PayPal"],
            ["unified_checkout", "rest_api"],
        )

    def test_existing_wallets_not_suggested_again(self) -> None:
        from anet_vas_smb_mcp.tools.move_tools import suggest_enhancement_rows

        ids = {row["id"] for row in suggest_enhancement_rows("SIM", [{"id": "wallets"}])}
        self.assertNotIn("wallets_in_uc", ids)
        ids = {row["id"] for row in suggest_enhancement_rows("SIM", [])}
        self.assertIn("wallets_in_uc", ids)


class DiscoveryReportTests(unittest.TestCase):
    def setUp(self) -> None:
        self.move = MoveToolHandler()
        self.files = gather("acceptjs_cim")

    def test_all_audiences(self) -> None:
        for audience in ("merchant_developer", "isv_developer", "sales_engineer", "merchant_owner", "support"):
            out = self.move.write_discovery_report(self.files, audience=audience)
            # Owner and sales reports are shared with non-developers: no file-name title.
            title = {
                "merchant_owner": "# Your move to Visa Acceptance Solutions SMB",
                "sales_engineer": "# Move scoping sheet",
            }.get(audience, "# ANET_DISCOVERY.md")
            self.assertIn(title, out, audience)
            self.assertIn("VAS SMB", out, audience)
            self.assertNotIn("migration", out.lower().replace("draft_migration_plan", ""), audience)

    def test_audience_shapes(self) -> None:
        dev = self.move.write_discovery_report(self.files, audience="developer")
        self.assertIn("## Evidence", dev)
        self.assertIn("## Next calls", dev)
        se = self.move.write_discovery_report(self.files, audience="sales_engineer")
        self.assertNotIn("## Evidence", se)
        self.assertIn("not a quote", se)
        owner = self.move.write_discovery_report(self.files, audience="merchant_owner")
        self.assertIn("## Optional extras", owner)
        self.assertNotIn("`check_replacement`", owner)
        isv = self.move.write_discovery_report(self.files, audience="isv")
        self.assertIn("multi-merchant", isv)
        support = self.move.write_discovery_report(self.files, audience="support")
        self.assertIn("## Go-live checks", support)

    def test_unknown_audience(self) -> None:
        out = self.move.write_discovery_report(self.files, audience="cfo")
        self.assertIn("Unknown audience", out)


class LegacyRefundPathTests(unittest.TestCase):
    def setUp(self) -> None:
        self.inventory = InventoryToolHandler()
        self.files = gather("aim_refund_replacement")

    def test_flagged_without_answer(self) -> None:
        out = self.inventory.check_replacement(self.files, answers=json.dumps({"product": "ANET API"}))
        self.assertIn("Remaining Authorize.Net payment path", out)
        self.assertIn("anet_legacy_refund_path", out)

    def test_allowed_with_answer_and_refund_only(self) -> None:
        out = self.inventory.check_replacement(
            self.files, answers=json.dumps({"product": "ANET API", "anet_legacy_refund_path": "yes"})
        )
        self.assertNotIn("Remaining Authorize.Net payment path", out)
        self.assertIn("refund/void-only path kept", out)

    def test_new_charge_on_anet_still_flagged(self) -> None:
        files = json.loads(self.files)
        files[0]["excerpt"] += '\n# "transactionType": "authCaptureTransaction"\n'
        out = self.inventory.check_replacement(
            json.dumps(files), answers=json.dumps({"product": "ANET API", "anet_legacy_refund_path": "yes"})
        )
        self.assertIn("Remaining Authorize.Net payment path", out)


class PackagingTests(unittest.TestCase):
    def test_build_bundles_skills(self) -> None:
        pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn("bundled_skills/**/*.md", pyproject)
        self.assertNotIn("requests", pyproject)
        self.assertIn("recursive-include skills *.md", (ROOT / "MANIFEST.in").read_text(encoding="utf-8"))
        self.assertIn("bundled_skills", (ROOT / "setup.py").read_text(encoding="utf-8"))

    def test_version_matches(self) -> None:
        import re

        from anet_vas_smb_mcp import __version__

        pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertEqual(re.search(r'^version = "([^"]+)"', pyproject, re.M).group(1), __version__)


if __name__ == "__main__":
    unittest.main()

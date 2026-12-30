"""Audience reports: merchant_owner and sales_engineer shapes, rule-text leaks, audience
normalisation, Virtual Terminal detection, and the move-wording tool aliases.

Runs offline over the eval corpus. No network, no payment.
"""

from __future__ import annotations

import json
import os
import re
import unittest
from pathlib import Path
from unittest import mock

from anet_vas_smb_mcp.tools.audience_reports import (
    AUDIENCE_IDS,
    normalize_audience,
    strip_assistant_rules,
)
from anet_vas_smb_mcp.tools.inventory_tools import InventoryToolHandler
from anet_vas_smb_mcp.tools.migration_tools import MigrationToolHandler
from anet_vas_smb_mcp.tools.move_tools import MoveToolHandler
from anet_vas_smb_mcp.tools.supervised_tools import SupervisedToolHandler
from anet_vas_smb_mcp.utils.catalog import load_move_catalog
from anet_vas_smb_mcp.utils.workstreams import TITLES, detect_workstreams

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "tests" / "eval" / "corpus"
PHP = "php-merchant-acceptjs-cim-arb"
SIM = "sales-sim-shop"
VT = "sales-vt-shop"

OWNER_SECTIONS = (
    "# Your move to Visa Acceptance Solutions SMB",
    "## What changes for you",
    "## What your customers will see",
    "## What stays the same",
    "## Your to-do list",
    "## Cutover timeline",
    "## Cost of waiting",
    "## Optional extras",
)
SALES_SECTIONS = (
    "# Move scoping sheet",
    "**Summary:**",
    "## Effort by workstream",
    "## Phases",
    "## Risk register",
    "## Questions to ask the merchant",
    "## Entitlement checks",
    "## Decision summary",
)

# Words and codes an owner should never have to decode.
# Product codes are matched case-sensitively ("the rest of your website" is fine; "REST" is not).
OWNER_JARGON = re.compile(
    r"\b(?:CIM|ARB|TMS|UC|AIM|SIM|DPM|AFDS|FME|JWT|MLE|API|REST|SDK|Accept\.js|Unified Checkout)\b"
    r"|(?i:\bwebhooks?\b|dual run|`|ANET_DISCOVERY|migration|\b[\w-]+\.(?:php|py|js|html|txt|md|json)\b|src/)"
)

# Rule text meant for the assistant (case-insensitive). Must never reach owner, sales, or support.
LEAK_PHRASES = (
    "do not",
    "don't",
    "this guide does not invent",
    "does not invent",
    "ask and wait",
    "locked",
    "manual" + " move warning",
    "wait before",
    "silence is not",
    "not assumed",
    "never invent",
)

_EXCERPTS: dict[str, str] = {}


def excerpts(case: str) -> str:
    if case not in _EXCERPTS:
        files, meta = SupervisedToolHandler().collect_excerpts(str(CORPUS / case / "src"), 40)
        assert not meta.get("error"), meta
        _EXCERPTS[case] = files
    return _EXCERPTS[case]


def report(case: str, audience: str, hint: str = "") -> str:
    return MoveToolHandler().write_discovery_report(excerpts(case), audience=audience, hint=hint)


def corpus_cases() -> list[str]:
    return sorted(p.name for p in CORPUS.iterdir() if (p / "src").is_dir())


class OwnerReportTests(unittest.TestCase):
    def test_sections_and_no_jargon(self) -> None:
        for case in (PHP, SIM, VT):
            out = report(case, "merchant_owner")
            with self.subTest(case=case):
                for section in OWNER_SECTIONS:
                    self.assertIn(section, out)
                hits = sorted({m.group(0) for m in OWNER_JARGON.finditer(out)})
                self.assertEqual(hits, [], f"jargon in owner report: {hits}")
                self.assertIn("- [ ] Keep your Authorize.Net account open for refunds", out)
                self.assertIn("- [ ] Get Visa Acceptance Solutions SMB Sandbox (test) and Production (live) access.", out)
                self.assertIn("- [ ] Train staff on the new portal", out)
                self.assertIn("Go-live day", out)
                self.assertIn("Authorize.Net refund-only period", out)
                self.assertIn("Retire Authorize.Net", out)
                self.assertNotRegex(out, r"\b20\d\d-\d\d-\d\d\b")  # no invented exact dates

    def test_data_transfer_todo_only_with_saved_cards_or_subscriptions(self) -> None:
        php = report(PHP, "merchant_owner")
        self.assertIn("- [ ] Request the official card-data transfer for your saved cards and recurring billing subscriptions.", php)
        self.assertIn("Official card-data transfer:", php)
        for case in (SIM, VT):
            out = report(case, "merchant_owner")
            with self.subTest(case=case):
                self.assertNotIn("Request the official card-data transfer", out)
                self.assertNotIn("Official card-data transfer:", out)

    def test_plain_words_for_products(self) -> None:
        php = report(PHP, "merchant_owner")
        self.assertIn("saved cards", php)
        self.assertIn("automatic recurring billing", php)
        self.assertIn("secure card storage", php)
        self.assertIn("the new checkout", php)

    def test_extras_hint_in_todo_and_no_pricing(self) -> None:
        out = report(SIM, "merchant_owner")
        self.assertIn("None suggested", out)
        self.assertIn("no pricing", out)
        self.assertNotRegex(out, r"[$€£]\s?\d")


class VirtualTerminalShopTests(unittest.TestCase):
    def test_vt_shop_maps_portal_products_and_sizes_small(self) -> None:
        out = report(VT, "merchant_owner")
        self.assertIn("Virtual Terminal in the new portal", out)
        self.assertNotIn("Invoicing in the new portal", out)
        self.assertNotIn("Pay by Link", out)
        self.assertIn("Rough size: small (portal setup and staff training", out)
        self.assertIn("Train staff on the new portal and Virtual Terminal", out)
        extras = out.split("## Optional extras", 1)[1]
        self.assertNotIn("Virtual Terminal", extras)
        self.assertNotIn("Payment links and email invoices", extras)

    def test_vt_shop_sales_sheet(self) -> None:
        out = report(VT, "sales_engineer")
        self.assertIn("Virtual Terminal", out.split("## Effort by workstream", 1)[0])
        self.assertIn("| Virtual Terminal (no code) | Virtual Terminal (VT) | in package |", out)
        self.assertNotIn("| Invoicing |", out)
        extras = out.split("## Optional extras to discuss", 1)[1].split("## Decision summary", 1)[0]
        self.assertNotIn("Virtual Terminal", extras)
        self.assertNotIn("Payment links and email invoices", extras)

    def test_docs_never_override_code_product(self) -> None:
        result = MoveToolHandler().analyze(excerpts(VT))
        self.assertEqual(result["product"], "ANET API")
        self.assertEqual(result["uses"].get("virtual_terminal"), "docs")
        dev = report(VT, "merchant_developer")
        self.assertIn("- Current integration: `ANET API`", dev)
        self.assertNotIn("Virtual Terminal for phone and mail orders:", dev)

    def test_hint_only_portal_merchant(self) -> None:
        files = json.dumps([{"path": "README.md", "excerpt": "Bakery back office. Phone orders only."}])
        move = MoveToolHandler()
        out = move.write_discovery_report(files, audience="owner", hint="Virtual Terminal")
        self.assertIn("Rough size: small (portal setup and staff training).", out)
        self.assertIn("a few days of portal setup and staff training", out)
        self.assertIn("the Authorize.Net Virtual Terminal for keyed payments", out)
        extras = out.split("## Optional extras", 1)[1]
        self.assertNotIn("Virtual Terminal", extras)
        self.assertNotIn("Payment links and email invoices", extras)
        sales = move.write_discovery_report(files, audience="sales", hint="Virtual Terminal")
        self.assertIn("Named by the user", sales)

    def test_invoicing_code_is_not_a_move_product(self) -> None:
        files = json.dumps(
            [{"path": "billing/invoices.js", "excerpt": "await anet.createInvoice({customer, amount});\n"}]
        )
        result = MoveToolHandler().analyze(files)
        self.assertNotEqual(result["product"], "Invoicing")
        self.assertNotIn("invoicing", result.get("uses") or {})
        ids = [row["id"] for row in detect_workstreams(result["product"], result["facts"], result["companions"])]
        self.assertNotIn("invoicing", ids)

    def test_suggest_enhancements_skips_portal_products_in_use(self) -> None:
        out = MoveToolHandler().suggest_enhancements(product="Virtual Terminal")
        self.assertNotIn("Virtual Terminal for phone and mail orders:", out)
        self.assertIn("Already in use", out)


class SalesReportTests(unittest.TestCase):
    def test_sections_and_workstreams_match_plan(self) -> None:
        sizes = (load_move_catalog().get("effort") or {}).get("sizes") or {}
        for case in (PHP, SIM, VT):
            out = report(case, "sales_engineer")
            result = MoveToolHandler().analyze(excerpts(case))
            with self.subTest(case=case):
                for section in SALES_SECTIONS:
                    self.assertIn(section, out)
                for row in detect_workstreams(result["product"], result["facts"], result["companions"]):
                    self.assertIn(f"| {TITLES[row['id']]} |", out)
                self.assertTrue(any(span in out for span in sizes.values()))
                self.assertIn("Refunds of Authorize.Net payments", out)
                self.assertNotIn("`", out)

    def test_summary_line_says_something(self) -> None:
        php = report(PHP, "sales_engineer")
        summary = next(line for line in php.splitlines() if line.startswith("**Summary:**"))
        for needle in ("Accept.js", "CIM", "ARB", "custom code", "checkout", "saved cards", "large"):
            self.assertIn(needle, summary)
        sim = report(SIM, "sales_engineer")
        self.assertIn("SIM on custom code", sim)

    def test_risk_register_is_conditional(self) -> None:
        php = report(PHP, "sales_engineer")
        self.assertIn("Stored-data transfer (CIM and ARB)", php)
        self.assertIn("Webhooks and order fulfillment", php)
        self.assertIn("official PCI-compliant data transfer", php)
        sim = report(SIM, "sales_engineer")
        self.assertNotIn("Stored-data transfer", sim)

    def test_business_questions(self) -> None:
        php = report(PHP, "sales_engineer")
        self.assertIn("Needed to start:", php)
        self.assertIn("Before go-live:", php)
        self.assertIn("Which countries and currencies do you sell in?", php)
        self.assertNotIn("jwt_form", php)
        self.assertNotIn("healthCheckUrl", php)

    def test_paypal_stays_in_package_and_follows_current_integration(self) -> None:
        files = json.dumps(
            [
                {
                    "path": "pay.php",
                    "excerpt": "<?php\n$tx->setTransactionType('authCaptureTransaction');\n"
                    "$controller = new CreateTransactionController($request);\n// PayPal express checkout via Authorize.Net\n$pp = new PayPalType();\n",
                }
            ]
        )
        inventory = InventoryToolHandler().inventory_anet_integration(files)
        self.assertIn("`PayPal`", inventory)
        self.assertIn("follows the current integration", inventory)
        self.assertIn("Current integration: `ANET API`", inventory)
        self.assertIn("`PayPal` moves to Unified Checkout, REST API. In the VAS SMB package.", inventory)
        self.assertNotIn("`PayPal` has no home in the VAS SMB package", inventory)
        self.assertIn("jwt_form", inventory)
        sales = MoveToolHandler().write_discovery_report(files, audience="sales_engineer")
        self.assertNotIn("| PayPal | no match in the VAS SMB package | confirm entitlement |", sales)
        self.assertNotIn("Confirm entitlement before committing: PayPal.", sales)
        owner = MoveToolHandler().write_discovery_report(files, audience="owner")
        self.assertNotIn("Confirm with your Visa Acceptance contact that your account includes PayPal.", owner)
        self.assertIn("PayPal", owner)
        hosted = json.dumps(
            [
                {
                    "path": "public/index.html",
                    "excerpt": "Amount: 1.00 USD. Gateway https://test.authorize.net/gateway/transact.dll payPal paypalLc successURL",
                },
                {
                    "path": "src/index.js",
                    "excerpt": (
                        'x_login x_amount: "1.00" x_type: "AUTH_CAPTURE" x_fp_hash '
                        "x_fp_sequence x_fp_timestamp fingerprint"
                    ),
                },
            ]
        )
        hosted_inventory = InventoryToolHandler().inventory_anet_integration(hosted)
        self.assertIn("Detected product: `SIM`", hosted_inventory)
        self.assertIn("Destination id: `unified_checkout`", hosted_inventory)
        self.assertIn("`PayPal`", hosted_inventory)
        self.assertIn("Current integration: `SIM`", hosted_inventory)
        self.assertIn("`PayPal` moves to Unified Checkout, REST API. In the VAS SMB package.", hosted_inventory)
        self.assertNotIn("`PayPal` has no home in the VAS SMB package", hosted_inventory)
        self.assertIn("jwt_form", hosted_inventory)


class LeakTests(unittest.TestCase):
    def test_no_assistant_rules_in_owner_sales_support(self) -> None:
        for case in corpus_cases():
            for audience in ("merchant_owner", "sales_engineer", "support"):
                out = report(case, audience).lower()
                with self.subTest(case=case, audience=audience):
                    for phrase in LEAK_PHRASES:
                        self.assertNotIn(phrase, out)
                    self.assertNotIn("notes for the assistant", out)

    def test_developer_reports_keep_rules_in_a_separate_block(self) -> None:
        out = report(PHP, "merchant_developer")
        self.assertIn("## Notes for the assistant", out)
        # Open questions are what the assistant asks the developer, kept word for word.
        body = out.split("## Open questions", 1)[0].lower()
        self.assertLess(out.index("## Open questions"), out.index("## Notes for the assistant"))
        for phrase in ("does not invent", "ask and wait", "not assumed"):
            self.assertNotIn(phrase, body)

    def test_sanitizer(self) -> None:
        text, removed = strip_assistant_rules("- Keep it. Do not invent steps. Fine.\n- Ask and wait.\nplain")
        self.assertEqual(text, "- Keep it. Fine.\nplain")
        self.assertEqual(removed, ["Do not invent steps.", "Ask and wait."])


class MleAndStoredDataWordingTests(unittest.TestCase):
    def test_mle_said_once_and_only_for_developers(self) -> None:
        dev = report(PHP, "merchant_developer")
        self.assertEqual(dev.count("Message-level encryption (MLE) becomes required"), 1)
        self.assertIn("March 1, 2027", dev)
        self.assertNotIn("Optional MLE is required", dev)
        for audience in ("merchant_owner", "sales_engineer", "support"):
            with self.subTest(audience=audience):
                self.assertNotIn("Message-level encryption (MLE) becomes required", report(PHP, audience))

    def test_suggest_enhancements_mle_once(self) -> None:
        out = MoveToolHandler().suggest_enhancements(product="SIM")
        self.assertEqual(out.count("(MLE)"), 1)
        self.assertNotIn("Optional MLE is required", out)
        self.assertIn("part of the core move, not an extra", out)

    def test_stored_data_notice_has_no_rule_text(self) -> None:
        notice = load_move_catalog()["stored_data_notice"]
        self.assertIn("official PCI-compliant data transfer", notice)
        self.assertNotIn("does not invent", notice.lower())


class EndingTests(unittest.TestCase):
    def test_business_reports_can_be_shared(self) -> None:
        for audience in ("merchant_owner", "sales_engineer", "support"):
            out = report(SIM, audience)
            with self.subTest(audience=audience):
                self.assertIn("shared as-is", out.replace("share this report as-is", "shared as-is"))
                self.assertNotIn("merchant's repository", out)

    def test_developer_reports_keep_repo_hint(self) -> None:
        for audience in ("merchant_developer", "isv_developer"):
            with self.subTest(audience=audience):
                self.assertIn("merchant's repository", report(SIM, audience))


class AudienceNormalisationTests(unittest.TestCase):
    def test_everyday_names(self) -> None:
        cases = {
            "Sales Engineer": "sales_engineer",
            "sales": "sales_engineer",
            "SE": "sales_engineer",
            "solutions-engineer": "sales_engineer",
            "owner": "merchant_owner",
            "Merchant Owner": "merchant_owner",
            "business owner": "merchant_owner",
            "dev": "merchant_developer",
            "Developer": "merchant_developer",
            "": "merchant_developer",
            "ISV": "isv_developer",
            "isv-developer": "isv_developer",
            "support agent": "support",
            "Support": "support",
            "onboarding team": "support",
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(normalize_audience(raw), expected)
        for audience in AUDIENCE_IDS:
            self.assertEqual(normalize_audience(audience), audience)

    def test_unknown_lists_valid_ids(self) -> None:
        out = MoveToolHandler().write_discovery_report(excerpts(SIM), audience="cfo")
        self.assertIn("Unknown audience `cfo`", out)
        for audience in AUDIENCE_IDS:
            self.assertIn(f"`{audience}`", out)

    def test_structured_block_for_every_audience(self) -> None:
        with mock.patch.dict(os.environ, {"ANET_VAS_STRUCTURED": "1"}):
            for audience in ("Merchant Owner", "Sales Engineer", "dev"):
                out = report(SIM, audience)
                with self.subTest(audience=audience):
                    self.assertIn('"anet_vas_structured": 1', out)
                    self.assertIn(f'"audience": "{normalize_audience(audience)}"', out)


class AliasTests(unittest.TestCase):
    def setUp(self) -> None:
        from anet_vas_smb_mcp import server

        self.server = server

    def test_registered(self) -> None:
        tools = set(self.server.mcp._tool_manager._tools)  # noqa: SLF001
        for name in ("draft_move_plan", "get_move_checklist"):
            self.assertIn(name, tools)
        for name in ("draft_migration_plan", "get_migration_checklist", "get_host_inventory", "list_blueprints"):
            self.assertNotIn(name, tools)

    def test_draft_move_plan_matches_old_name(self) -> None:
        from anet_vas_smb_mcp.utils.tool_result import tool_text

        files = excerpts(SIM)
        answers = json.dumps({"environment": "sandbox", "jwt_form": "shared_secret"})
        new = tool_text(self.server.draft_move_plan(files=files, answers=answers))
        self.assertIn("# Move build plan", new)

    def test_move_checklist(self) -> None:
        new = self.server.get_move_checklist()
        self.assertTrue(new.startswith("# Move checklist"))
        self.assertNotIn("# Migration checklist", new)

    def test_owner_and_sales_checklist(self) -> None:
        for audience in ("owner", "Sales Engineer", "merchant_owner"):
            out = MigrationToolHandler().get_migration_checklist(audience=audience)
            with self.subTest(audience=audience):
                self.assertIn("official PCI-compliant data transfer", out)
                self.assertIn("Keep your Authorize.Net account open for refunds", out)
                self.assertIn("- [ ]", out)
                self.assertNotIn("`", out)
                self.assertNotIn("migration", out.lower())
        dev = MigrationToolHandler().get_migration_checklist(audience="dev")
        self.assertIn("apitest.visaacceptance.com", dev)
        self.assertIn("Unknown audience", MigrationToolHandler().get_migration_checklist(audience="cfo"))

    def test_overview_says_move(self) -> None:
        overview = MigrationToolHandler().get_integration_overview()
        self.assertIn("# Authorize.Net → VAS SMB move overview", overview)
        self.assertIn("draft_move_plan", overview)
        self.assertIn("get_move_checklist", overview)


if __name__ == "__main__":
    unittest.main()

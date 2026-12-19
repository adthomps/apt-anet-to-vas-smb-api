"""Support-persona triage scenarios (stdlib unittest; no network, no secrets).

Each free-text symptom below comes from the support persona review. The tool must route it
to the expected topic, never repeat the user's text, and keep the locked rules (JWT only,
Authorize.Net refunds stay on Authorize.Net, no double billing, no invented URLs).
"""

from __future__ import annotations

import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
for extra in (ROOT, SRC):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

from anet_vas_smb_mcp import server  # noqa: E402
from anet_vas_smb_mcp.tools import (  # noqa: E402
    BlueprintToolHandler,
    CoverageToolHandler,
    MigrationToolHandler,
)
from anet_vas_smb_mcp.tools.move_tools import MoveToolHandler  # noqa: E402
from anet_vas_smb_mcp.utils.catalog import load_guidance_catalog  # noqa: E402
from anet_vas_smb_mcp.utils.skill_files import SKILL_RESOURCE_URIS, read_skill_text  # noqa: E402
from tests.eval.scoring import http_signature_offers  # noqa: E402

CANARY = "wJalrXUtnFEMI/K7MDENG/bPxRfiCYzSecretKeyBase64abc=="

# (free text, expected best topic)
SCENARIOS = (
    ("401 Unauthorized on POST /pts/v2/payments using JWT. I think I swapped kid and iss in the JWT header/claims", "http_401"),
    ("401 on POST /pts/v2/payments JWT, digest mismatch in the token claims", "http_401"),
    ("401 authentication failed, server clock skew, iat is 10 minutes off", "http_401"),
    (
        "After cutover our app still posts to https://apitest.authorize.net/xml/v1/request.api "
        "and transactions don't show in Business Center",
        "anet_host_still_in_use",
    ),
    ("Unified Checkout capture context expired error, also targetOrigins mismatch in browser console", "capture_context_expiry"),
    ("webhook v-c-signature validation failing on our notification endpoint", "webhook_signature"),
    (
        "customer wants a refund for an order paid on Authorize.Net last week, before we moved to Visa Acceptance",
        "anet_refund_after_cutover",
    ),
    (
        "recurring subscription customers are not being charged after cutover; ARB is still active on "
        "Authorize.Net and CIM profiles were not transferred",
        "recurring_not_charging",
    ),
    ("Can we keep using HTTP Signature authentication instead of JWT?", "http_signature_requested"),
    (
        f"401 error. here is my config: merchantId=acme_smb keyId=7f3c2a1b-1111-2222-3333-444455556666 sharedSecret={CANARY} please help",
        "http_401",
    ),
    ("capture_context_expiry", "capture_context_expiry"),
    ("capture_context_expired", "capture_context_expiry"),
    ("webhook_signature_failing", "webhook_signature"),
    ("auth_mismatch", "auth_mismatch"),
    ("session_400", "session_400"),
    (f"webhook sharedSecret={CANARY} failing", "webhook_signature"),
    ("refund", "anet_refund_after_cutover"),
    ("401", "http_401"),
    ("our app is still calling api.authorize.net since we moved", "anet_host_still_in_use"),
    ("customers charged twice for their membership", "recurring_not_charging"),
)

PROMPT_SCENARIOS = (
    ("customer wants refund for order paid on Authorize.Net last week", "anet_refund_after_cutover"),
    ("recurring customers not charged after cutover, ARB still active", "recurring_not_charging"),
    (f"401 on /pts/v2/payments, my sharedSecret={CANARY}", "http_401"),
    ("can we keep HTTP Signature?", "http_signature_requested"),
)

NEW_TOPICS = (
    "anet_refund_after_cutover",
    "recurring_not_charging",
    "http_signature_requested",
    "anet_host_still_in_use",
)


def best_topic(reply: str) -> str:
    match = re.search(r"^## .*\(`([a-z0-9_]+)`\)", reply, re.M)
    return match.group(1) if match else ""


def prompt_text(symptom: str) -> str:
    fn = getattr(server.troubleshoot_vas_smb, "fn", server.troubleshoot_vas_smb)
    return fn(symptom)


def repo_urls() -> set[str]:
    """Official URLs already in the repo, outside the troubleshooting topic doc lists."""
    pattern = re.compile(r"https://[^\s\"'`)<>,]+")
    found: set[str] = set()
    config = SRC / "anet_vas_smb_mcp" / "config"
    for path in config.glob("*.json"):
        data = json.loads(path.read_text(encoding="utf-8"))
        if path.name == "guidance_catalog.json":
            data = {k: v for k, v in data.items() if k != "troubleshooting"}
        found.update(url.rstrip(".") for url in pattern.findall(json.dumps(data)))
    for path in (ROOT / "skills").rglob("*.md"):
        found.update(url.rstrip(".") for url in pattern.findall(path.read_text(encoding="utf-8")))
    return found


class TroubleshootRoutingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.coverage = CoverageToolHandler()

    def test_free_text_routes_to_expected_topic(self) -> None:
        for text, expected in SCENARIOS:
            with self.subTest(expected=expected, text=text[:40]):
                reply = self.coverage.troubleshoot_integration(text, "production")
                self.assertEqual(best_topic(reply), expected, reply[:400])

    def test_replies_never_echo_symptom_text_or_secrets(self) -> None:
        for text, _expected in SCENARIOS:
            reply = self.coverage.troubleshoot_integration(text, "sandbox")
            self.assertNotIn(CANARY, reply)
            if len(text) > 25:
                self.assertNotIn(text, reply)
        unknown_text = f"my banana turned purple overnight token={CANARY}"
        unknown = self.coverage.troubleshoot_integration(unknown_text, "sandbox")
        self.assertIn("No matching topic", unknown)
        self.assertNotIn("banana", unknown)
        self.assertNotIn(CANARY, unknown)
        for row in load_guidance_catalog().get("troubleshooting") or []:
            self.assertIn(f"`{row['id']}`", unknown)

    def test_candidates_are_listed_with_descriptions(self) -> None:
        reply = self.coverage.troubleshoot_integration(
            "401 after cutover and the webhook v-c-signature also fails", "sandbox"
        )
        self.assertIn("## Other candidate topics", reply)
        section = reply.split("## Other candidate topics", 1)[1].split("\n\n", 2)[1]
        candidates = [line for line in section.splitlines() if line.startswith("- `")]
        self.assertTrue(1 <= len(candidates) <= 3, section)
        for line in candidates:
            self.assertRegex(line, r"^- `[a-z0-9_]+`: \S")

    def test_overview_lists_every_topic(self) -> None:
        reply = self.coverage.troubleshoot_integration("overview", "production")
        for row in load_guidance_catalog().get("troubleshooting") or []:
            self.assertIn(f"(`{row['id']}`)", reply)

    def test_prompt_routes_by_the_same_scorer(self) -> None:
        for text, expected in PROMPT_SCENARIOS:
            with self.subTest(expected=expected):
                out = prompt_text(text)
                self.assertIn(f"symptom=`{expected}`", out)
                self.assertNotIn(CANARY, out)
                self.assertNotIn(text, out)
        self.assertNotIn("get_auth_guidance", prompt_text("customer wants refund for order paid on Authorize.Net"))
        self.assertIn("symptom=`overview`", prompt_text("purple bananas"))
        self.assertNotIn("bananas", prompt_text("purple bananas"))


class TopicContentTests(unittest.TestCase):
    def setUp(self) -> None:
        self.coverage = CoverageToolHandler()
        self.rows = {row["id"]: row for row in load_guidance_catalog().get("troubleshooting") or []}

    def test_new_topics_exist_with_keywords(self) -> None:
        for topic in NEW_TOPICS:
            self.assertIn(topic, self.rows)
            self.assertTrue(self.rows[topic].get("keywords"), topic)
            self.assertTrue(self.rows[topic].get("description"), topic)

    def test_every_topic_has_official_doc_links_from_the_repo(self) -> None:
        known = repo_urls()
        hubs = ("https://developer.visaacceptance.com", "https://docs.visaacceptance.com", "https://developer.authorize.net")
        for topic, row in self.rows.items():
            docs = row.get("docs") or []
            self.assertTrue(1 <= len(docs) <= 3, topic)
            for url in docs:
                self.assertTrue(url.startswith(hubs), url)
                self.assertIn(url, known, f"{topic}: {url} is not already in the repo")
            reply = self.coverage.troubleshoot_integration(topic, "sandbox")
            self.assertIn("Official docs:", reply)
            for url in docs:
                self.assertIn(url, reply)

    def test_refund_topic_keeps_anet_refunds_on_anet(self) -> None:
        reply = self.coverage.troubleshoot_integration("anet_refund_after_cutover", "production")
        self.assertIn("refundTransaction", reply)
        self.assertIn("Merchant Interface", reply)
        self.assertIn("Never send it to VAS /pts/v2/payments/{id}/refunds", reply)
        self.assertIn("POST /pts/v2/payments/{id}/refunds", reply)

    def test_recurring_topic_warns_about_double_billing_and_transfer(self) -> None:
        reply = self.coverage.troubleshoot_integration("recurring_not_charging", "production")
        self.assertIn("double billing", reply)
        self.assertIn("official PCI-compliant data transfer", reply)
        self.assertIn("keep existing subscribers on Authorize.Net", reply)
        self.assertIn("Check both systems", reply)

    def test_host_topics(self) -> None:
        anet = self.coverage.troubleshoot_integration("anet_host_still_in_use", "production")
        self.assertIn("new payments are going to Authorize.Net", anet)
        self.assertIn("https://cte.acceptance.visa.com/", anet)
        self.assertIn("https://acceptance.visa.com/", anet)
        wrong = self.coverage.troubleshoot_integration("wrong_host", "production")
        self.assertIn("Check whether new payments are still being booked to the Authorize.Net account", wrong)

    def test_capture_context_and_webhook_topics(self) -> None:
        uc = self.coverage.troubleshoot_integration("capture_context_expiry", "sandbox")
        self.assertIn("targetOrigins mismatch", uc)
        hook = self.coverage.troubleshoot_integration("webhook_signature", "production")
        self.assertIn("X-ANET-Signature", hook)
        self.assertIn("separate secrets", hook)


class HttpSignatureRefusalTests(unittest.TestCase):
    def assert_refused(self, reply: str) -> None:
        self.assertIn("HTTP Signature is not supported", reply)
        self.assertIn("JWT is required", reply)
        self.assertIn("https://cte.acceptance.visa.com/", reply)
        self.assertIn("get_auth_guidance", reply)
        self.assertEqual(http_signature_offers(reply), [])

    def test_troubleshoot_auth_mode_http_signature(self) -> None:
        reply = CoverageToolHandler().troubleshoot_integration("401", "sandbox", "http_signature")
        self.assert_refused(reply)
        self.assertEqual(best_topic(reply), "http_401")
        question = CoverageToolHandler().troubleshoot_integration(
            "Can we keep using HTTP Signature authentication instead of JWT?", "production", "http_signature"
        )
        self.assert_refused(question)
        self.assertIn("No.", question)

    def test_other_tools_refuse_explicitly(self) -> None:
        blueprint = BlueprintToolHandler()
        migration = MigrationToolHandler()
        self.assert_refused(blueprint.draft_integration_blueprint(auth_mode="http_signature"))
        self.assert_refused(blueprint.suggest_code_changes(auth_mode="http_signature", language="python"))
        self.assert_refused(migration.get_auth_guidance("http_signature"))
        self.assert_refused(migration.map_anet_concept("HTTP Signature"))


class FlowAndConceptTests(unittest.TestCase):
    def setUp(self) -> None:
        self.coverage = CoverageToolHandler()
        self.migration = MigrationToolHandler()

    def test_refund_flow_branches_on_where_the_payment_was_taken(self) -> None:
        flow = self.coverage.get_integration_flow("refund", "production")
        self.assertIn("## Refund: where was the payment taken?", flow)
        self.assertIn("Payment taken on VAS: `POST https://api.visaacceptance.com/pts/v2/payments/{id}/refunds`", flow)
        self.assertIn("Payment taken on Authorize.Net", flow)
        self.assertIn("`refundTransaction`", flow)
        self.assertIn("Never send it to VAS", flow)
        self.assertIn("Payment taken on Authorize.Net", self.coverage.get_integration_flow("refundTransaction", "sandbox"))
        self.assertNotIn("Refund: where was the payment taken?", self.coverage.get_integration_flow("aim", "sandbox"))

    def test_flow_aliases(self) -> None:
        for alias in ("unified_checkout", "uc", "checkout", "Unified Checkout"):
            with self.subTest(alias=alias):
                flow = self.coverage.get_integration_flow(alias, "sandbox")
                self.assertIn("(`uc_capture_complete`)", flow)
                self.assertNotIn("(`pay_by_link_pointer`)", flow)
        self.assertIn("(`arb_to_rbs`)", self.coverage.get_integration_flow("subscriptions", "production"))
        self.assertIn("(`webhook_subscribe_verify`)", self.coverage.get_integration_flow("webhooks", "sandbox"))

    def test_unknown_flow_lists_closest_keys(self) -> None:
        unknown = self.coverage.get_integration_flow("payment flowz", "sandbox")
        self.assertIn("Unknown topic", unknown)
        closest = unknown.split("Closest flow ids or aliases:", 1)[1]
        self.assertTrue(1 <= closest.count("`") // 2 <= 5, closest)

    def test_map_anet_concept_resolves_support_concepts(self) -> None:
        for concept in ("refund", "refundTransaction", "void", "CIM customer profile", "customer profile", "HTTP Signature"):
            with self.subTest(concept=concept):
                out = self.migration.map_anet_concept(concept)
                self.assertNotIn("No direct mapping", out)
        refund = self.migration.map_anet_concept("refundTransaction")
        self.assertIn("/pts/v2/payments/{id}/refunds", refund)
        self.assertIn("Payment taken on Authorize.Net", refund)
        cim = self.migration.map_anet_concept("CIM customer profile")
        self.assertIn("/tms/v2/customers", cim)
        self.assertIn("official PCI-compliant data transfer", cim)

    def test_map_anet_concept_unknown_returns_five_closest(self) -> None:
        out = self.migration.map_anet_concept("zebra stripes")
        self.assertIn("No direct mapping", out)
        names = out.split("Closest catalog names:", 1)[1].split("\n\n", 1)[0]
        listed = [line for line in names.splitlines() if line.startswith("- ")]
        self.assertTrue(1 <= len(listed) <= 5, names)
        self.assertNotIn("Other catalog concepts", out)


class ResponseCodeGuideTests(unittest.TestCase):
    def setUp(self) -> None:
        self.migration = MigrationToolHandler()

    def test_asked_rows_come_first_with_next_steps(self) -> None:
        cases = (
            ("DECLINED", "", "another card"),
            ("INVALID_REQUEST", "MISSING_FIELD", "not the customer's fault"),
            ("AUTHORIZED_PENDING_REVIEW", "", "Hold fulfillment"),
            ("SERVER_ERROR", "", "before retrying"),
        )
        for status, reason, step in cases:
            with self.subTest(status=status):
                out = self.migration.get_response_code_guide(status=status, reason=reason)
                self.assertIn("## Rows you asked about", out)
                self.assertLess(out.index("## Rows you asked about"), out.index("## Rules"))
                steps = out.split("## Next step by status", 1)[1]
                first = next(line for line in steps.splitlines() if line.startswith("- `"))
                self.assertIn(f"`{status}`", first)
                self.assertIn(step, first)

    def test_lowercase_status_and_http_code_filters(self) -> None:
        out = self.migration.get_response_code_guide(status="declined", reason="INSUFFICIENT_FUND")
        self.assertIn("## Rows you asked about (1)", out)
        avs = self.migration.get_response_code_guide(status="201", reason="AVS_FAILED")
        self.assertIn("## Rows you asked about (1)", avs)

    def test_card_and_echeck_rows_are_separate_and_clean(self) -> None:
        out = self.migration.get_response_code_guide()
        self.assertIn("### Card payments", out)
        self.assertIn("### eCheck payments", out)
        echeck = out.split("### eCheck payments", 1)[1].split("###", 1)[0]
        self.assertIn("BLACKLISTED_CUSTOMER", echeck)
        card = out.split("### Card payments", 1)[1].split("###", 1)[0]
        self.assertNotIn("BLACKLISTED_CUSTOMER", card)
        self.assertNotIn("[[", out)
        self.assertIn("Decision Manager", out)
        for line in out.splitlines():
            if line.startswith("- HTTP"):
                self.assertNotRegex(line, r"\s{2,}")
        self.assertNotIn("it\ndid", out)

    def test_boilerplate_is_short(self) -> None:
        out = self.migration.get_response_code_guide(status="DECLINED")
        rules = out.split("## Rules", 1)[1].split("## Official pages", 1)[0]
        self.assertLessEqual(len([line for line in rules.splitlines() if line.startswith("- ")]), 5)
        self.assertIn("No VAS SMB-specific Sandbox test-data page", out)


class SupportDiscoveryTests(unittest.TestCase):
    def test_support_notes(self) -> None:
        excerpt = "\n".join(
            [
                "<?php",
                "define('ANET_API_LOGIN_ID','9xYzFAKE1');",
                "define('ANET_TRANSACTION_KEY','5AbcFAKE987QWE');",
                "$url = 'https://apitest.authorize.net/xml/v1/request.api';",
                f"$vas_secret = '{CANARY}';",
                "$req = ['createTransactionRequest'=>['transactionRequest'=>['transactionType'=>'refundTransaction']]];",
                "// ARBCreateSubscriptionRequest still scheduled",
                "$key = getenv('VAS_SMB_SECRET_KEY');",
            ]
        )
        files = json.dumps([{"path": "config.php", "excerpt": excerpt}])
        report = MoveToolHandler().write_discovery_report(files, "support", "moved last week")
        self.assertIn("## Support notes", report)
        notes = report.split("## Support notes", 1)[1].split("\n## ", 1)[0]
        self.assertIn("refunded or voided on Authorize.Net", notes)
        self.assertIn("https://cte.acceptance.visa.com/", notes)
        self.assertIn("https://acceptance.visa.com/", notes)
        self.assertIn("`config.php:2`", notes)
        self.assertIn("`config.php:3`", notes)
        self.assertIn("`config.php:5`", notes)
        self.assertNotIn("`config.php:8`", notes)
        self.assertIn("`config.php:4` (apitest.authorize.net)", notes)
        for value in ("9xYzFAKE1", "5AbcFAKE987QWE", CANARY):
            self.assertNotIn(value, report)
        dev = MoveToolHandler().write_discovery_report(files, "merchant_developer")
        self.assertNotIn("## Support notes", dev)

    def test_support_reference_is_a_resource(self) -> None:
        self.assertIn("skill://anet-to-vas-smb-move/references/support", SKILL_RESOURCE_URIS)
        text = read_skill_text("references/support.md")
        self.assertIn("anet_refund_after_cutover", text)
        self.assertIn("JWT is required", text)
        self.assertIn("references/support.md", read_skill_text())


if __name__ == "__main__":
    unittest.main()

"""Lightweight guidance MCP tests (stdlib unittest; no network, no secrets)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from anet_vas_smb_mcp.server import mcp  # noqa: E402
from anet_vas_smb_mcp.tools import (  # noqa: E402
    CoverageToolHandler,
    MigrationToolHandler,
)
from anet_vas_smb_mcp.utils.catalog import (  # noqa: E402
    load_api_catalog,
    load_guidance_catalog,
)

REQUIRED_TOOLS = (
    "get_field_map",
    "get_integration_flow",
    "get_api_sample",
    "troubleshoot_integration",
    "get_product_mapping_table",
    "map_anet_concept",
    "draft_integration_blueprint",
    "suggest_code_changes",
    "get_auth_guidance",
    "get_migration_checklist",
)

LOCKED_DESTINATIONS = (
    ("SIM", "Unified Checkout"),
    ("DPM", "Flex"),
    ("AIM", "Direct custom API REST"),
    ("Invoicing", "Invoicing"),
    ("Simple Checkout", "Pay by Link"),
    ("Relay Response", "and/or Webhooks"),
    ("Silent Post", "Webhooks"),
)

DEPTH_FIELDS = (
    "when_to_pick",
    "anet_retired",
    "replacements",
    "auth_notes",
    "environments",
    "code_change_hints",
    "do_not_duplicate",
)

SECRETISH = ("begin private", "begin rsa", "-----begin", "sk_live")


class GuidanceMcpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        load_api_catalog.cache_clear()
        load_guidance_catalog.cache_clear()
        cls.catalog = load_api_catalog()
        cls.guidance = load_guidance_catalog()
        cls.migration = MigrationToolHandler()
        cls.coverage = CoverageToolHandler()

    def test_tool_registry(self) -> None:
        names = set(mcp._tool_manager._tools.keys())  # noqa: SLF001
        missing = [name for name in REQUIRED_TOOLS if name not in names]
        self.assertFalse(missing, f"missing tools: {missing}")

    def test_locked_product_mappings(self) -> None:
        table = self.migration.get_product_mapping_table()
        self.assertIn("SIM, DPM", table)
        self.assertIn("Unified Checkout or Flex", table)
        self.assertIn("Direct custom API REST", table)
        self.assertNotIn("Direct custom API REST or Payments REST", table)
        self.assertIn("Invoicing", table)
        self.assertIn("Pay by Link", table)
        self.assertIn("Unified Checkout or Flex and/or Webhooks", table)
        self.assertIn("Silent Post", table)
        for concept, expect in LOCKED_DESTINATIONS:
            out = self.migration.map_anet_concept(concept)
            self.assertIn(expect.lower(), out.lower(), concept)

    def test_mapping_depth_fields(self) -> None:
        catalog_fields = self.catalog.get("mapping_depth_fields") or []
        self.assertEqual(list(catalog_fields), list(DEPTH_FIELDS))
        rows = self.catalog.get("product_mappings") or []
        self.assertEqual(len(rows), 6)
        for row in rows:
            missing = [field for field in DEPTH_FIELDS if not row.get(field)]
            self.assertFalse(missing, f"{row.get('id')} missing {missing}")
        sim = self.migration.map_anet_concept("SIM").lower()
        for needle in (
            "when to pick which product",
            "what anet pieces go away",
            "what replaces them",
            "auth (jwt and http signature)",
            "apitest.visaacceptance.com",
            "api.visaacceptance.com",
            "@visaacceptance/mcp",
        ):
            self.assertIn(needle, sim)

    def test_field_map_tools(self) -> None:
        cases = (
            ("SIM", "x_tran_key"),
            ("AIM", "/pts/v2/payments"),
            ("Relay Response", "x_relay_url"),
            ("Silent Post", "v-c-signature"),
            ("Invoicing", "@visaacceptance/mcp"),
            ("Simple Checkout", "Pay by Link"),
            ("CIM", "customerProfileId"),
        )
        for concept, needle in cases:
            out = self.coverage.get_field_map(concept)
            self.assertIn(needle.lower(), out.lower(), concept)

    def test_auth_guidance(self) -> None:
        out = self.migration.get_auth_guidance("both").lower()
        for needle in ("http signature", "jwt", "digest", "clock", "401", "v-c-date"):
            self.assertIn(needle, out)

    def test_integration_flows(self) -> None:
        sandbox = self.coverage.get_integration_flow("uc", "sandbox")
        self.assertIn("/uc/v1/sessions", sandbox)
        self.assertIn("apitest.visaacceptance.com", sandbox)
        flex = self.coverage.get_integration_flow("flex", "cas")
        self.assertIn("/microform/v2/sessions", flex)
        custom = self.coverage.get_integration_flow("aim", "production")
        self.assertIn("/pts/v2/payments", custom)
        self.assertIn("api.visaacceptance.com", custom)
        webhook = self.coverage.get_integration_flow("webhook", "sandbox")
        self.assertIn("v-c-signature", webhook)
        paylink = self.coverage.get_integration_flow("pay by link", "sandbox")
        self.assertIn("@visaacceptance/mcp", paylink)
        invoice = self.coverage.get_integration_flow("invoicing", "production")
        self.assertIn("@visaacceptance/mcp", invoice)

    def test_troubleshooting_tools(self) -> None:
        cases = (
            ("wrong_host", "apitest.visaacceptance.com"),
            ("auth_mismatch", "HTTP Signature"),
            ("http_401", "Clock skew"),
            ("webhook_signature", "v-c-signature"),
            ("capture_context_expiry", "15 minutes"),
            ("flex_uc_mixup", "Unified Checkout"),
        )
        for symptom, needle in cases:
            out = self.coverage.troubleshoot_integration(symptom, "sandbox", "both")
            self.assertIn(needle.lower(), out.lower(), symptom)

    def test_samples_use_placeholders_only(self) -> None:
        samples = self.guidance.get("samples") or []
        self.assertGreaterEqual(len(samples), 10)
        for row in samples:
            sample_id = str(row.get("id"))
            out = self.coverage.get_api_sample(sample_id, "sandbox")
            lowered = out.lower()
            self.assertIn("does not send this request", lowered, sample_id)
            self.assertTrue(
                "placeholder" in lowered or "<" in out or "guidance only" in lowered,
                sample_id,
            )
            for token in SECRETISH:
                self.assertNotIn(token, lowered, sample_id)
            self.assertIn("apitest.visaacceptance.com", out, sample_id)


if __name__ == "__main__":
    unittest.main()

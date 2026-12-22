"""Phase 5 backlog, PCI packet, cutover checklist, prompts, and read-only HTTP guards."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from tests.start_answers import AIM_START  # noqa: E402

import anet_vas_smb_mcp.server as server  # noqa: E402
from anet_vas_smb_mcp.tools.inventory_tools import InventoryToolHandler  # noqa: E402
from anet_vas_smb_mcp.tools.migration_tools import MigrationToolHandler  # noqa: E402
from anet_vas_smb_mcp.tools.move_tools import MoveToolHandler  # noqa: E402
from anet_vas_smb_mcp.tools.ops_deliverables import (  # noqa: E402
    cutover_runbook,
    export_move_backlog,
    is_local_source,
    pci_transfer_packet,
)

CIM_FILES = json.dumps(
    [
        {
            "path": "cim/profile.js",
            "excerpt": "createCustomerProfileRequest customerProfileId paymentProfileId",
        },
        {
            "path": "pay.js",
            "excerpt": "createTransactionRequest AUTH_CAPTURE",
        },
    ]
)


class OpsDeliverableTests(unittest.TestCase):
    def test_pci_packet_lists_metadata_without_inventing_counts(self) -> None:
        text = pci_transfer_packet([{"id": "CIM"}, {"id": "ARB"}])
        self.assertIn("PCI data-transfer readiness packet", text)
        self.assertIn("Active customer-profile count", text)
        self.assertIn("Counts stay unanswered until the merchant pulls them", text)
        self.assertNotIn("12 profiles", text)
        self.assertEqual(pci_transfer_packet([{"id": "Reporting"}]), "")

    def test_plan_and_report_include_packet_when_cim_present(self) -> None:
        plan = InventoryToolHandler().draft_migration_plan(
            files=CIM_FILES,
            answers=json.dumps(
                {
                    **AIM_START,
                    "product": "ANET API",
                    "q_product_names": "ANET API",
                    "q_saved_cards": "yes",
                    "cim_arb_manual_move_ack": "yes",
                }
            ),
        )
        self.assertIn("PCI data-transfer readiness packet", plan)
        report = MoveToolHandler().write_discovery_report(CIM_FILES)
        self.assertIn("PCI data-transfer readiness packet", report)
        support = MoveToolHandler().write_discovery_report(CIM_FILES, audience="support")
        self.assertIn("PCI data-transfer readiness packet", support)
        self.assertNotIn("does not invent", support.lower())
        self.assertNotIn("do not", support.lower())

    def test_checklist_asks_for_refund_window(self) -> None:
        open_window = MigrationToolHandler().get_migration_checklist()
        self.assertIn("Refund window: unanswered", open_window)
        named = MigrationToolHandler().get_migration_checklist(refund_window_days="90")
        self.assertIn("Refund window: 90 days", named)
        self.assertIn("Day-1 alerts", named)
        self.assertIn("does not send a payment", cutover_runbook("90"))

    def test_backlog_formats(self) -> None:
        md = export_move_backlog("# plan\n- `pay.js:12`", ["checkout", "arb_to_subscriptions"], "markdown")
        self.assertIn("Keep ARB until", md)
        self.assertIn("`pay.js:12`", md)
        csv_text = export_move_backlog("# plan", ["checkout"], "csv")
        self.assertIn("MOVE-01", csv_text)
        payload = json.loads(export_move_backlog("# plan", ["checkout"], "json"))
        self.assertEqual(payload["tickets"][0]["workstream"], "checkout")

    def test_read_only_http_blocks_local_scan_and_apply(self) -> None:
        self.assertTrue(is_local_source("/tmp/shop"))
        self.assertFalse(is_local_source("https://github.com/acme/shop"))
        previous = server.READ_ONLY_HTTP
        server.READ_ONLY_HTTP = True
        try:
            gather = server.supervised_handler.gather_anet_excerpts  # registry already loaded
            refused = __import__("asyncio").run(server.gather_anet_excerpts(source="/tmp/shop"))
            refused_text = refused if isinstance(refused, str) else str(getattr(refused, "content", refused))
            self.assertIn("read-only streamable-http", refused_text)
            applied = __import__("asyncio").run(server.apply_file_writes(proposals="[]"))
            applied_text = applied if isinstance(applied, str) else str(getattr(applied, "content", applied))
            self.assertIn("apply_file_writes", applied_text)
            self.assertIn("disabled", applied_text)
        finally:
            server.READ_ONLY_HTTP = previous
            from anet_vas_smb_mcp.utils.runtime_flags import set_read_only_http

            set_read_only_http(previous)
        self.assertTrue(callable(gather))

    def test_new_prompts_are_registered(self) -> None:
        names = set(getattr(server.mcp._prompt_manager, "_prompts", {}).keys())  # noqa: SLF001
        for name in (
            "assess_anet_repo",
            "plan_mle_2027_readiness",
            "audit_cutover_readiness",
            "triage_post_cutover_issue",
        ):
            self.assertIn(name, names)


if __name__ == "__main__":
    unittest.main()

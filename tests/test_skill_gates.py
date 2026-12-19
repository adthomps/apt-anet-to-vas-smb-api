"""Skill gates: refuse-start, one current server, conflict-stop, MCP authority.

Stdlib unittest. No network, no secrets.
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from anet_vas_smb_mcp.server import mcp  # noqa: E402
from anet_vas_smb_mcp.tools import (  # noqa: E402
    CoverageToolHandler,
    InventoryToolHandler,
    MigrationToolHandler,
    SupervisedToolHandler,
)
from anet_vas_smb_mcp.utils.destination import conflict_reply  # noqa: E402
from anet_vas_smb_mcp.utils.skill_files import read_skill_text  # noqa: E402
from anet_vas_smb_mcp.utils.skill_gates import (  # noqa: E402
    AUTH_PARAGRAPH,
    GATHER_TO_CHECK_TOOLS,
    auth_paragraph_stale,
    missing_gather_to_check_tools,
    start_refusal,
)

SIM_FILES = json.dumps(
    [
        {
            "path": "public/index.html",
            "excerpt": "Amount: 1.00 USD. Gateway https://test.authorize.net/gateway/transact.dll",
        },
        {
            "path": "src/index.js",
            "excerpt": (
                'x_login, x_method: "CC", x_type: "AUTH_CAPTURE", x_amount: "1.00", '
                "x_fp_sequence, x_fp_timestamp, x_fp_hash, x_relay_response: \"FALSE\""
            ),
        },
    ]
)


class SkillGateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.inventory = InventoryToolHandler()
        cls.coverage = CoverageToolHandler()
        cls.migration = MigrationToolHandler()
        cls.supervised = SupervisedToolHandler(cls.inventory)

    def test_identity_allows_current_server_and_names_gates(self) -> None:
        identity = self.inventory.get_guidance_identity()
        self.assertIn("JWT only", identity)
        self.assertIn("HTTP Signature is out", identity)
        self.assertIn("Migration start: `allowed`", identity)
        self.assertIn("Connect one current `anet-vas-smb-mcp` server before gather", identity)
        self.assertIn("owns destination, JWT claims, MLE, hosts, and open questions", identity)
        self.assertIn("Web search and other-demo HTTP Signature are not fallbacks", identity)
        self.assertIn("Do not continue to catalog, sample, or plan until inventory is internally consistent", identity)
        for name in GATHER_TO_CHECK_TOOLS:
            if name == "get_guidance_identity":
                continue
            self.assertIn(f"`{name}`", identity)

    def test_stale_auth_and_missing_tools_refuse_start(self) -> None:
        self.assertFalse(auth_paragraph_stale(AUTH_PARAGRAPH))
        self.assertTrue(auth_paragraph_stale("HTTP Signature is fine for a sandbox proof of concept."))
        self.assertTrue(auth_paragraph_stale("Finish JWT by September 2026."))
        stale = start_refusal("HTTP Signature is fine for a sandbox proof of concept.")
        self.assertIn("Migration start refused", stale)
        self.assertIn("Auth paragraph is stale", stale)
        missing = start_refusal(AUTH_PARAGRAPH, registered=["get_guidance_identity"])
        self.assertIn("Missing gather-to-check tools", missing)
        self.assertIn("`gather_anet_excerpts`", missing)
        self.assertEqual(missing_gather_to_check_tools(list(GATHER_TO_CHECK_TOOLS)), [])

        with patch(
            "anet_vas_smb_mcp.utils.skill_gates.registered_tool_names",
            return_value=["get_guidance_identity"],
        ):
            refused = self.inventory.get_guidance_identity()
            self.assertIn("Migration start refused", refused)
            inventory = self.inventory.inventory_anet_integration(SIM_FILES)
            self.assertIn("Migration start refused", inventory)
            plan = self.inventory.draft_migration_plan(files=SIM_FILES)
            self.assertIn("Migration start refused", plan)
            catalog = self.coverage.get_catalog_endpoint("uc_session")
            self.assertIn("Migration start refused", catalog)
            sample = self.coverage.get_api_sample("uc_session")
            self.assertIn("Migration start refused", sample)

    def test_conflict_stop_shows_both_and_blocks_catalog_sample_plan(self) -> None:
        reply = conflict_reply("DPM", [("map", "unified_checkout"), ("field_map", "flex")])
        self.assertIn("Stop and show both", reply)
        self.assertIn("Do not ask the user to resolve a lock", reply)
        self.assertIn("internally consistent", reply)
        self.assertIn("`map` returned `unified_checkout`", reply)
        self.assertIn("`field_map` returned `flex`", reply)

        with patch(
            "anet_vas_smb_mcp.utils.destination.destination_conflict",
            return_value=[("map", "unified_checkout"), ("field_map", "flex")],
        ), patch(
            "anet_vas_smb_mcp.tools.inventory_tools.destination_conflict",
            return_value=[("map", "unified_checkout"), ("field_map", "flex")],
        ):
            inventory = self.inventory.inventory_anet_integration(SIM_FILES)
            self.assertIn("Destination conflict", inventory)
            self.assertNotIn("## Open questions", inventory)
            plan = self.inventory.draft_migration_plan(files=SIM_FILES)
            self.assertIn("Destination conflict", plan)
            mapped = self.migration.map_anet_concept("SIM")
            self.assertIn("Destination conflict", mapped)
            field_map = self.coverage.get_field_map("SIM")
            self.assertIn("Destination conflict", field_map)
            catalog = self.coverage.get_catalog_endpoint("uc_session", files=SIM_FILES)
            self.assertIn("Destination conflict", catalog)
            sample = self.coverage.get_api_sample("uc_session")
            self.assertIn("Destination conflict", sample)

    def test_skill_and_registry_name_the_gates(self) -> None:
        skill = read_skill_text()
        self.assertIn("Connect one current `anet-vas-smb-mcp` server before gather", skill)
        self.assertIn("Refuse to start the migration when gather-to-check tools are missing", skill)
        self.assertIn("owns destination, JWT claims, MLE, hosts, and open questions", skill)
        self.assertIn("Web search and other-demo HTTP Signature are not fallbacks", skill)
        self.assertIn("Do not continue to catalog, sample, or plan until inventory is internally consistent", skill)
        names = set(mcp._tool_manager._tools)  # noqa: SLF001
        self.assertFalse([name for name in GATHER_TO_CHECK_TOOLS if name not in names])


if __name__ == "__main__":
    unittest.main()

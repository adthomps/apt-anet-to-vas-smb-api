"""Phase 4: scan_id session store, typed args, structuredContent, and tool cuts."""

from __future__ import annotations

import asyncio
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from anet_vas_smb_mcp.domain.tool_args import coerce_json_text  # noqa: E402
from anet_vas_smb_mcp.server import (  # noqa: E402
    draft_move_plan,
    gather_anet_excerpts,
    get_catalog_endpoint,
    get_environment_guide,
    inventory_anet_integration,
    mcp,
    read_move_state,
    save_move_state,
)
from anet_vas_smb_mcp.services.session_store import (  # noqa: E402
    MAX_SCANS,
    clear_scans,
    get_scan,
    remember_scan,
    scan_count,
    set_session_key,
)
from anet_vas_smb_mcp.tools.inventory_tools import InventoryToolHandler  # noqa: E402
from anet_vas_smb_mcp.tools.supervised_tools import SupervisedToolHandler  # noqa: E402
from anet_vas_smb_mcp.utils.tool_result import tool_text  # noqa: E402

SIM_FILES = json.dumps(
    [
        {
            "path": "checkout.html",
            "excerpt": 'form action="https://test.authorize.net/gateway/transact.dll" x_fp_hash amount 12.00 USD',
        }
    ]
)
SIM_WALK_FILES = json.dumps(
    [
        {
            "path": "checkout.html",
            "excerpt": (
                'SIM hosted form. fingerprint x_fp_hash x_fp_sequence x_fp_timestamp x_login '
                'form action="https://test.authorize.net/gateway/transact.dll" amount 12.00 USD'
            ),
        }
    ]
)


class SessionStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        set_session_key("")
        clear_scans()

    def tearDown(self) -> None:
        set_session_key("")
        clear_scans()

    def test_remember_and_lookup(self) -> None:
        scan_id = remember_scan(files_json=SIM_FILES, target="/tmp/shop", mode="local_dir")
        self.assertTrue(scan_id.startswith("scan_"))
        record = get_scan(scan_id)
        self.assertIsNotNone(record)
        assert record is not None
        self.assertIn("checkout.html", record.files_json)
        self.assertEqual(record.mode, "local_dir")

    def test_secret_paths_are_not_stored(self) -> None:
        files = json.dumps(
            [
                {"path": ".env", "excerpt": "TRANSACTION_KEY=supersecret"},
                {"path": "pay.js", "excerpt": "createTransactionRequest"},
            ]
        )
        scan_id = remember_scan(files_json=files, refused=[".env"])
        record = get_scan(scan_id)
        assert record is not None
        self.assertNotIn("supersecret", record.files_json)
        self.assertNotIn(".env", record.files_json)
        self.assertIn("pay.js", record.files_json)

    def test_lru_cap(self) -> None:
        ids = [remember_scan(files_json=SIM_FILES, target=str(i)) for i in range(MAX_SCANS + 3)]
        self.assertEqual(scan_count(), MAX_SCANS)
        self.assertIsNone(get_scan(ids[0]))
        self.assertIsNotNone(get_scan(ids[-1]))

    def test_ten_folder_walk_plus_follow_up_keeps_first_scan(self) -> None:
        self.assertGreaterEqual(MAX_SCANS, 20)
        walk = [remember_scan(files_json=SIM_WALK_FILES, target=f"folder-{i}") for i in range(10)]
        follow_up = [remember_scan(files_json=SIM_WALK_FILES, target=f"again-{i}") for i in range(10)]
        self.assertEqual(scan_count(), 20)
        self.assertIsNotNone(get_scan(walk[0]))
        self.assertIsNotNone(get_scan(follow_up[-1]))
        inventory = tool_text(inventory_anet_integration(scan_id=walk[0]))
        self.assertIn("Detected product: `SIM`", inventory)
        self.assertIn("Unified Checkout", inventory)
        plan = tool_text(draft_move_plan(scan_id=walk[0]))
        self.assertIn("# Move build plan", plan)
        self.assertIn("Unified Checkout", plan)
        catalog = tool_text(get_catalog_endpoint("POST /pts/v2/payments", scan_id=walk[0]))
        self.assertIn("Unified Checkout", catalog)
        self.assertNotIn("Scan refused", catalog)

    def test_session_lru_does_not_evict_another_session(self) -> None:
        set_session_key("session-a")
        first = remember_scan(files_json=SIM_FILES, target="session-a-first")
        set_session_key("session-b")
        for i in range(MAX_SCANS):
            remember_scan(files_json=SIM_FILES, target=f"session-b-{i}")
        set_session_key("session-a")
        self.assertIsNotNone(get_scan(first))
        set_session_key("")


class ScanIdHandoffTests(unittest.TestCase):
    def setUp(self) -> None:
        set_session_key("")
        clear_scans()

    def tearDown(self) -> None:
        set_session_key("")
        clear_scans()

    def test_inventory_returns_scan_id_and_plan_accepts_it(self) -> None:
        inventory = InventoryToolHandler().inventory_anet_integration(SIM_FILES)
        self.assertIn("scan_id:", inventory)
        scan_id = inventory.split("scan_id: `", 1)[1].split("`", 1)[0]
        plan = tool_text(draft_move_plan(scan_id=scan_id, jwt_form="shared_secret"))
        self.assertIn("# Move build plan", plan)

    def test_gather_scan_id_feeds_inventory(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "pay.js").write_text(
                "createTransactionRequest AUTH_CAPTURE amount 4.50\n", encoding="utf-8"
            )
            gathered = SupervisedToolHandler().gather_anet_excerpts(tmp)
        self.assertIn("scan_id:", gathered)
        scan_id = gathered.split("scan_id: `", 1)[1].split("`", 1)[0]
        again = tool_text(inventory_anet_integration(scan_id=scan_id))
        self.assertIn("Detected product", again)

    def test_unknown_scan_id_refuses_without_files(self) -> None:
        reply = tool_text(draft_move_plan(scan_id="scan_missing"))
        self.assertIn("Unknown or expired", reply)
        self.assertIn("gather", reply.lower())
        self.assertNotIn("Locked destination: Unidentified", reply)

    def test_evicted_scan_id_refuses_instead_of_unidentified(self) -> None:
        ids = [remember_scan(files_json=SIM_WALK_FILES, target=str(i)) for i in range(MAX_SCANS + 1)]
        evicted = ids[0]
        self.assertIsNone(get_scan(evicted))
        inventory = tool_text(inventory_anet_integration(scan_id=evicted))
        plan = tool_text(draft_move_plan(scan_id=evicted))
        catalog = tool_text(get_catalog_endpoint("POST /pts/v2/payments", scan_id=evicted))
        for reply in (inventory, plan, catalog):
            self.assertIn("# Scan refused", reply)
            self.assertIn("Unknown or expired", reply)
            self.assertIn("evicted", reply)
            self.assertIn("gather_anet_excerpts", reply)
            self.assertNotIn("Detected product: `unidentified`", reply)
            self.assertNotIn("Locked destination: Unidentified", reply)

    def test_explicit_files_win_over_scan_id(self) -> None:
        reply = tool_text(draft_move_plan(files=SIM_FILES, scan_id="scan_missing"))
        self.assertIn("# Move build plan", reply)


class StructuredAndRegistryTests(unittest.TestCase):
    def test_inventory_returns_structured_content(self) -> None:
        result = inventory_anet_integration(files=SIM_FILES)
        self.assertFalse(isinstance(result, str))
        structured = getattr(result, "structuredContent", None) or {}
        self.assertEqual(structured.get("kind"), "inventory")
        self.assertIn("scan_id", structured)
        self.assertIn("Detected product", tool_text(result))

    def test_aliases_and_merged_tools_are_gone(self) -> None:
        names = set(mcp._tool_manager._tools)  # noqa: SLF001
        for name in (
            "draft_migration_plan",
            "get_migration_checklist",
            "get_host_inventory",
            "list_blueprints",
            "ping_environment",
        ):
            self.assertNotIn(name, names)
        self.assertIn("get_environment_guide", names)
        self.assertIn("read_move_state", names)
        self.assertIn("save_move_state", names)
        self.assertNotIn("move_state", names)

    def test_environment_guide_hosts_topic(self) -> None:
        text = get_environment_guide(topic="hosts")
        self.assertIn("https://apitest.visaacceptance.com", text)
        self.assertIn("Sandbox", text)

    def test_json_text_accepts_objects(self) -> None:
        payload = [{"path": "a.js", "excerpt": "x"}]
        self.assertEqual(json.loads(coerce_json_text(payload))[0]["path"], "a.js")

    def test_catalog_resources_registered(self) -> None:
        resources = getattr(mcp._resource_manager, "_resources", {})  # noqa: SLF001
        uris = set(resources)
        self.assertIn("catalog://blueprints", uris)
        self.assertIn("catalog://host_inventory", uris)


class MoveStateTests(unittest.TestCase):
    def test_save_requires_confirm(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            refused = asyncio.run(save_move_state(root=tmp, answers='{"language":"python"}'))
            self.assertIn("confirm", refused)
            self.assertFalse((Path(tmp) / "ANET_MOVE_STATE.json").exists())
            saved = asyncio.run(
                save_move_state(
                    root=tmp,
                    answers='{"language":"python"}',
                    confirm="yes",
                )
            )
            self.assertIn("Move state saved", saved)
            loaded = asyncio.run(read_move_state(root=tmp))
            self.assertIn("python", loaded)
            self.assertIn("user claim", loaded)


class ProgressTests(unittest.TestCase):
    def test_gather_reports_progress_when_context_asks(self) -> None:
        seen: list[tuple[float, float | None, str | None]] = []

        class FakeCtx:
            async def report_progress(self, progress, total=None, message=None):
                seen.append((progress, total, message))

        async def run() -> str:
            with tempfile.TemporaryDirectory() as tmp:
                Path(tmp, "pay.js").write_text("createTransactionRequest\n", encoding="utf-8")
                reply = await gather_anet_excerpts(source=tmp, ctx=FakeCtx())  # type: ignore[arg-type]
                return tool_text(reply)

        text = asyncio.run(run())
        self.assertIn("Gathered excerpts", text)
        self.assertTrue(seen)


if __name__ == "__main__":
    unittest.main()

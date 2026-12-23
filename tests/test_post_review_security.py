"""Post-update security regressions: structured leaks, HTTP read-only mode,
move-state hardening, apply conflict, and session-scoped scan ids.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from anet_vas_smb_mcp import server  # noqa: E402
from anet_vas_smb_mcp.server import (  # noqa: E402
    apply_file_writes,
    draft_move_plan,
    gather_anet_excerpts,
    move_state,
    propose_file_writes,
    start_server,
)
from anet_vas_smb_mcp.services.github_scanner import _github_token  # noqa: E402
from anet_vas_smb_mcp.services.move_state import load_move_state, save_move_state  # noqa: E402
from anet_vas_smb_mcp.services.session_store import (  # noqa: E402
    clear_scans,
    get_scan,
    remember_scan,
    set_session_key,
)
from anet_vas_smb_mcp.tools.supervised_tools import SupervisedToolHandler  # noqa: E402
from anet_vas_smb_mcp.utils.runtime_flags import set_read_only_http  # noqa: E402
from anet_vas_smb_mcp.utils.tool_result import tool_text  # noqa: E402

CANARY = "supersecretvalue_CANARY_9f3a"
SIM_FILES = json.dumps(
    [
        {
            "path": "checkout.html",
            "excerpt": (
                "x_login x_fp_hash x_fp_sequence x_amount "
                "https://secure.authorize.net/gateway/transact.dll"
            ),
        }
    ]
)
AIM_FILES = json.dumps(
    [
        {
            "path": "charge.py",
            "excerpt": (
                "createTransactionRequest AUTH_CAPTURE amount 4.50 "
                "https://apitest.authorize.net/xml/v1/request.api"
            ),
        }
    ]
)


def _blob(result: object) -> str:
    text = tool_text(result)
    structured = getattr(result, "structuredContent", None)
    return text + "\n" + json.dumps(structured, ensure_ascii=True)


class _RootsSession:
    def __init__(self, root: str) -> None:
        self.root = root

    def check_client_capability(self, caps: object) -> bool:
        roots = getattr(caps, "roots", None)
        elicit = getattr(caps, "elicitation", None)
        return bool(roots) or bool(elicit)

    async def list_roots(self) -> object:
        root = type("Root", (), {"uri": self.root})()
        return type("Listed", (), {"roots": [root]})()


class _Ctx:
    def __init__(self, root: str, confirm: bool = False) -> None:
        self.session = _RootsSession(root)
        self._confirm = confirm
        self._root = root

    async def elicit(self, message: str = "", schema: object = None) -> object:
        if not self._confirm:
            return type("Result", (), {"action": "decline", "data": None})()
        data = type("Data", (), {"source": self._root})()
        return type("Result", (), {"action": "accept", "data": data})()


class StructuredLeakTests(unittest.TestCase):
    def test_hint_and_native_answers_are_masked_in_structured_content(self) -> None:
        hinted = draft_move_plan(files=SIM_FILES, jwt_form=f"transactionKey={CANARY}")
        self.assertNotIn(CANARY, _blob(hinted))
        native = draft_move_plan(
            files=SIM_FILES,
            answers={"transactionKey": CANARY, "jwt_form": "shared_secret"},
        )
        self.assertNotIn(CANARY, _blob(native))
        string_answers = draft_move_plan(
            files=SIM_FILES,
            answers=json.dumps({"apiKey": CANARY, "jwt_form": "shared_secret"}),
        )
        self.assertNotIn(CANARY, _blob(string_answers))


class ReadOnlyHttpTests(unittest.TestCase):
    def setUp(self) -> None:
        self.previous = server.READ_ONLY_HTTP
        server.READ_ONLY_HTTP = True
        set_read_only_http(True)

    def tearDown(self) -> None:
        server.READ_ONLY_HTTP = self.previous
        set_read_only_http(self.previous)

    def test_start_server_sets_read_only_http(self) -> None:
        server.READ_ONLY_HTTP = False
        set_read_only_http(False)
        with mock.patch.object(server.mcp, "run"):
            start_server("streamable-http")
        self.assertTrue(server.READ_ONLY_HTTP)
        server.READ_ONLY_HTTP = True

    def test_http_refuses_local_state_and_writes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "pay.js").write_text("createTransactionRequest\n", encoding="utf-8")
            gathered = asyncio.run(gather_anet_excerpts(source=tmp))
            self.assertIn("read-only streamable-http", tool_text(gathered))
            fixtures = asyncio.run(gather_anet_excerpts(source="tests/fixtures"))
            self.assertIn("read-only streamable-http", tool_text(fixtures))
            empty = asyncio.run(gather_anet_excerpts(source="", ctx=_Ctx(tmp, confirm=True)))  # type: ignore[arg-type]
            self.assertIn("read-only streamable-http", tool_text(empty))
            moved = asyncio.run(move_state(action="load", root=tmp))
            self.assertIn("move_state", tool_text(moved))
            proposed = asyncio.run(
                propose_file_writes(proposals="[]", files=SIM_FILES, root=tmp)
            )
            self.assertIn("propose_file_writes", tool_text(proposed))
            applied = asyncio.run(apply_file_writes(proposals="[]", root=tmp))
            self.assertIn("apply_file_writes", tool_text(applied))
            self.assertFalse((Path(tmp) / "ANET_MOVE_STATE.json").exists())

    def test_http_suppresses_github_token_without_opt_in(self) -> None:
        with mock.patch.dict(os.environ, {"ANET_VAS_SMB_GITHUB_TOKEN": "ghp_not_a_real_token"}):
            self.assertEqual(_github_token(), "")
        with mock.patch.dict(
            os.environ,
            {
                "ANET_VAS_SMB_GITHUB_TOKEN": "ghp_not_a_real_token",
                "ANET_VAS_SMB_HTTP_ALLOW_GITHUB_TOKEN": "1",
            },
        ):
            self.assertEqual(_github_token(), "ghp_not_a_real_token")


class WorkspaceRootTests(unittest.TestCase):
    def test_stdio_refuses_roots_outside_workspace(self) -> None:
        with tempfile.TemporaryDirectory() as workspace, tempfile.TemporaryDirectory() as outside:
            Path(outside, "secret.txt").write_text("keep-out\n", encoding="utf-8")
            ctx = _Ctx(workspace)
            proposed = asyncio.run(
                propose_file_writes(
                    proposals=json.dumps([{"path": "pay.js", "content": "const x = 1;\n"}]),
                    files=SIM_FILES,
                    answers=json.dumps(
                        {
                            "product": "SIM",
                            "environment": "sandbox",
                            "language": "javascript",
                            "jwt_form": "shared_secret",
                            "origin": "https://shop.example",
                        }
                    ),
                    root=outside,
                    ctx=ctx,  # type: ignore[arg-type]
                )
            )
            self.assertIn("workspace roots", tool_text(proposed))
            self.assertNotIn("keep-out", tool_text(proposed))
            moved = asyncio.run(move_state(action="load", root=outside, ctx=ctx))  # type: ignore[arg-type]
            self.assertIn("workspace roots", tool_text(moved))


class MoveStateHardeningTests(unittest.TestCase):
    def test_symlink_camelcase_size_and_load_mask(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            outside = root / "outside.json"
            outside.write_text('{"language":"python"}\n', encoding="utf-8")
            link = root / "ANET_MOVE_STATE.json"
            link.symlink_to(outside)
            refused_save = save_move_state(
                root=str(root), answers='{"language":"python"}', confirm="yes"
            )
            self.assertIn("symlink", refused_save)
            refused_load = load_move_state(root=str(root))
            self.assertIn("symlink", refused_load)
            link.unlink()
            saved = save_move_state(
                root=str(root),
                answers=json.dumps(
                    {
                        "language": "python",
                        "transactionKey": CANARY,
                        "apiKey": CANARY,
                        "privateKey": CANARY,
                        "signatureKey": CANARY,
                    }
                ),
                confirm="yes",
            )
            self.assertIn("Move state saved", saved)
            stored = (root / "ANET_MOVE_STATE.json").read_text(encoding="utf-8")
            self.assertNotIn(CANARY, stored)
            self.assertNotIn("transactionKey", stored)
            planted = {
                "version": 1,
                "answers": {"note": {"value": f"transactionKey={CANARY}", "source": "user claim"}},
            }
            (root / "ANET_MOVE_STATE.json").write_text(json.dumps(planted), encoding="utf-8")
            loaded = load_move_state(root=str(root))
            self.assertNotIn(CANARY, loaded)
            self.assertIn("quoted from scanned code", loaded)
            (root / "ANET_MOVE_STATE.json").write_bytes(b"{" + b"a" * 70_000)
            huge = load_move_state(root=str(root))
            self.assertIn("64 KB", huge)


class ApplyConflictTests(unittest.TestCase):
    def test_apply_stops_on_product_claim_conflict(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "pay.js"
            applied = asyncio.run(
                apply_file_writes(
                    proposals=json.dumps([{"path": "pay.js", "content": "const x = 1;\n"}]),
                    files=AIM_FILES,
                    answers=json.dumps({"product": "SIM", "write_confirm": "yes"}),
                    root=tmp,
                )
            )
            text = tool_text(applied)
            self.assertIn("Apply writes refused", text)
            self.assertFalse(target.exists())


class ScanSessionTests(unittest.TestCase):
    def tearDown(self) -> None:
        set_session_key("")
        clear_scans()

    def test_scan_id_entropy_and_session_isolation(self) -> None:
        clear_scans()
        set_session_key("session-a")
        scan_id = remember_scan(files_json=SIM_FILES, target="/tmp/a", mode="local_dir")
        self.assertEqual(len(scan_id), len("scan_") + 32)
        self.assertIsNotNone(get_scan(scan_id))
        set_session_key("session-b")
        self.assertIsNone(get_scan(scan_id))
        set_session_key("session-a")
        self.assertIsNotNone(get_scan(scan_id))

    def test_concurrent_propose_keeps_ready_status(self) -> None:
        handler = SupervisedToolHandler()
        answers = json.dumps(
            {
                "environment": "sandbox",
                "language": "javascript",
                "jwt_form": "p12",
                "capture": "capture",
                "bill_to": "no",
                "follow_on": "none",
                "partner_integration": "no",
                "secret_store": "process environment variables",
                "cim_arb_manual_move_ack": "yes",
                "amount": "4.50",
                "currency": "USD",
            }
        )
        proposals = json.dumps([{"path": "pay.js", "content": "const amount = '<AMOUNT_FROM_ANSWER>';\n"}])
        errors: list[str] = []

        def worker() -> None:
            reply = handler.propose_file_writes(proposals=proposals, answers=answers, files=AIM_FILES)
            if handler.last_validation.status != "ready":
                errors.append(reply)

        threads = [threading.Thread(target=worker) for _ in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()

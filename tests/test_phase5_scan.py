"""Phase 5 two-pass scan, manifest audit, and mixed-tree folder suggestions."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from anet_vas_smb_mcp.domain.manifest_audit import (  # noqa: E402
    audit_manifests,
    render_manifest_audit,
)
from anet_vas_smb_mcp.domain.scan_limits import MAX_FILE_BYTES  # noqa: E402
from anet_vas_smb_mcp.domain.scan_rank import select_ranked_paths  # noqa: E402
from anet_vas_smb_mcp.server import mcp as _mcp  # noqa: E402, F401
from anet_vas_smb_mcp.services.local_scanner import _gather_local  # noqa: E402
from anet_vas_smb_mcp.tools.inventory_tools import InventoryToolHandler  # noqa: E402
from anet_vas_smb_mcp.tools.supervised_tools import SupervisedToolHandler  # noqa: E402

SIM_CHARGE = (
    "x_fp_hash x_fp_sequence x_fp_timestamp x_login "
    'form.action = "https://test.authorize.net/gateway/transact.dll";\n'
)


class RankedScanTests(unittest.TestCase):
    def test_payment_file_beats_alphabetical_truncation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for index in range(45):
                (root / f"a{index:02d}.js").write_text("console.log('noise');\n", encoding="utf-8")
            (root / "z_checkout.js").write_text(SIM_CHARGE, encoding="utf-8")
            items, meta = _gather_local(root, 40)
        self.assertIsInstance(items, list)
        paths = [item["path"] for item in items if not item.get("refused")]
        self.assertIn("z_checkout.js", paths)
        self.assertEqual(len(paths), 40)
        self.assertIn("Ranked", meta.get("note") or "")

    def test_manifests_are_kept_when_over_the_cap(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "package.json").write_text(
                '{"dependencies":{"authorizenet":"1.0.0"},"engines":{"node":">=12.0.0"}}\n',
                encoding="utf-8",
            )
            for index in range(45):
                (root / f"n{index:02d}.js").write_text("export const n = 1;\n", encoding="utf-8")
            (root / "pay.js").write_text("createTransactionRequest AUTH_CAPTURE\n", encoding="utf-8")
            items, _meta = _gather_local(root, 40)
        paths = [item["path"] for item in items if not item.get("refused")]
        self.assertIn("package.json", paths)
        self.assertIn("pay.js", paths)

    def test_secret_paths_stay_refused_and_unread(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".env").write_text("TRANSACTION_KEY=secret-value\n", encoding="utf-8")
            (root / "charge.js").write_text("createTransactionRequest\n", encoding="utf-8")
            items, _meta = _gather_local(root, 40)
        refused = [item for item in items if item.get("refused")]
        usable = [item for item in items if not item.get("refused")]
        self.assertEqual([item["path"] for item in refused], [".env"])
        self.assertEqual([item["path"] for item in usable], ["charge.js"])
        self.assertNotIn("secret-value", json.dumps(usable))

    def test_select_ranked_paths_prefers_score_over_name(self) -> None:
        rows = [{"path": f"a{index:02d}.js", "score": 1} for index in range(5)]
        rows.append({"path": "z_pay.js", "score": 90})
        chosen = select_ranked_paths(rows, 3)
        paths = [row["path"] for row in chosen]
        self.assertIn("z_pay.js", paths)
        self.assertEqual(len(paths), 3)

    def test_github_ranks_payment_path_over_early_noise(self) -> None:
        tree_paths = [f"a{index:02d}.js" for index in range(12)] + ["src/checkout.js", "package.json"]
        tree = {"tree": [{"type": "blob", "path": path, "size": 20} for path in tree_paths], "truncated": False}
        fetched: list[str] = []

        def fake_get(url: str, accept: str = "text/plain", max_bytes: int = MAX_FILE_BYTES):
            if "git/trees" in url:
                return json.dumps(tree), ""
            if url.endswith("/repos/acme/shop"):
                return json.dumps({"default_branch": "main"}), ""
            fetched.append(url)
            if url.endswith("package.json"):
                return '{"dependencies":{"authorizenet":"1.0.0"}}', ""
            if url.endswith("checkout.js"):
                return SIM_CHARGE, ""
            return "console.log('noise');\n", ""

        with mock.patch("anet_vas_smb_mcp.services.github_scanner._http_get_text", side_effect=fake_get):
            items, meta = __import__(
                "anet_vas_smb_mcp.tools.supervised_tools", fromlist=["_gather_github"]
            )._gather_github("https://github.com/acme/shop", 5)
        self.assertIsInstance(items, list)
        paths = [item["path"] for item in items if not item.get("refused")]
        self.assertIn("src/checkout.js", paths)
        self.assertIn("package.json", paths)
        self.assertLessEqual(len(paths), 5)
        self.assertIn("Ranked", meta.get("note") or "")
        self.assertTrue(any(url.endswith("checkout.js") for url in fetched))


class ManifestAuditTests(unittest.TestCase):
    def test_sdk_gateway_and_runtime_are_reported(self) -> None:
        items = [
            {
                "path": "package.json",
                "excerpt": json.dumps(
                    {
                        "dependencies": {"authorizenet": "1.0.8", "stripe": "14.0.0"},
                        "engines": {"node": ">=12.0.0"},
                    }
                ),
            },
            {"path": "pay.js", "excerpt": "require('authorizenet'); createTransactionRequest"},
        ]
        audit = audit_manifests(items)
        self.assertTrue(audit["anet_packages"])
        self.assertIn("Stripe", audit["other_gateways"])
        self.assertTrue(audit["coexistence_warning"])
        self.assertEqual(audit["runtimes"][0]["status"], "below")
        text = render_manifest_audit(audit)
        self.assertIn("Coexistence warning", text)
        self.assertIn("below the listed 14.21.3", text)
        self.assertIn("does not send a payment", text)

    def test_gather_includes_manifest_audit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "package.json").write_text(
                '{"dependencies":{"authorizenet":"1.0.8","stripe":"12.0.0"},"engines":{"node":">=18"}}\n',
                encoding="utf-8",
            )
            (root / "charge.js").write_text(
                "const ApiContracts = require('authorizenet');\ncreateTransactionRequest AUTH_CAPTURE\n",
                encoding="utf-8",
            )
            reply = SupervisedToolHandler().gather_anet_excerpts(tmp)
        self.assertIn("Manifest audit", reply)
        self.assertIn("authorizenet", reply)
        self.assertIn("Coexistence warning", reply)
        self.assertIn("Stripe", reply)


class MixedTreeFolderTests(unittest.TestCase):
    def test_mixed_tree_suggests_subfolders(self) -> None:
        files = json.dumps(
            [
                {"path": "sim/order.js", "excerpt": SIM_CHARGE},
                {
                    "path": "acceptjs/pay.js",
                    "excerpt": "Accept.js Accept.dispatchData opaqueData cardNumber",
                },
            ]
        )
        inventory = InventoryToolHandler().inventory_anet_integration(files)
        self.assertIn("Mixed tree", inventory)
        self.assertIn("Suggested sources", inventory)
        self.assertIn("`sim`", inventory)
        self.assertIn("`acceptjs`", inventory)
        self.assertIn("Pass that folder as `source`", inventory)


if __name__ == "__main__":
    unittest.main()

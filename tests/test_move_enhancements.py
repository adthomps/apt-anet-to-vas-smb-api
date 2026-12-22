"""Move-plan destination gate, replacement leftovers, answer checks, and skill copies."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from anet_vas_smb_mcp.server import anet_to_vas_workflow  # noqa: E402
from anet_vas_smb_mcp.tools import InventoryToolHandler, SupervisedToolHandler  # noqa: E402
from anet_vas_smb_mcp.tools.supervised_tools import SKIP_DIR_NAMES  # noqa: E402
from anet_vas_smb_mcp.utils.ready_answers import (  # noqa: E402
    answer_status,
    normalize_page_url,
    normalize_payment_types,
)


class MoveEnhancementTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.inventory = InventoryToolHandler()
        cls.supervised = SupervisedToolHandler(cls.inventory)

    def test_plan_without_source_ignores_destination_argument(self) -> None:
        plan = self.inventory.draft_migration_plan(destination="unified_checkout")
        self.assertIn("Identified product: `unidentified`", plan)
        self.assertIn("Destination used: Unidentified. Do not invent a destination.", plan)
        self.assertNotIn("Destination used: unified_checkout", plan)
        self.assertNotIn("Destination used: Unified Checkout", plan)
        self.assertNotIn("- destination: unified_checkout", plan)

    def test_replacement_flags_sim_fingerprint_and_hmac(self) -> None:
        result = self.inventory.check_replacement(
            files=json.dumps(
                [
                    {
                        "path": "checkout.js",
                        "excerpt": (
                            "x_fp_sequence x_fp_timestamp "
                            'Signature: keyid="merchant", algorithm="HmacSHA256" POST /uc/v1/sessions'
                        ),
                    }
                ]
            ),
            product="SIM",
        )
        self.assertIn("SIM fingerprint", result)
        self.assertIn("request-signature", result)
        self.assertIn("Pass: `no`", result)

    def test_gather_skips_wrangler(self) -> None:
        self.assertIn(".wrangler", SKIP_DIR_NAMES)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "pay.js").write_text(
                "createTransactionRequest AUTH_CAPTURE https://apitest.authorize.net/xml/v1/request.api\n",
                encoding="utf-8",
            )
            hidden = root / ".wrangler" / "tmp"
            hidden.mkdir(parents=True)
            (hidden / "worker.js").write_text("x_fp_hash transact.dll\n", encoding="utf-8")
            report = self.supervised.gather_anet_excerpts(source=str(root))
        self.assertNotIn(".wrangler", report)
        self.assertNotIn("x_fp_hash", report)
        self.assertIn("Usable files: 1", report)
        self.assertIn("Detected product: `ANET API`", report)

    def test_receipt_cancel_and_payment_types(self) -> None:
        self.assertEqual(normalize_page_url("https://checkout.example/receipt")[0], "ok")
        self.assertEqual(normalize_page_url("http://checkout.example/receipt")[0], "invalid")
        self.assertEqual(normalize_payment_types("PANENTRY, APPLEPAY")[0], "ok")
        self.assertEqual(normalize_payment_types("NOT_A_TYPE")[0], "invalid")
        self.assertFalse(answer_status("receipt_url", "http://checkout.example/receipt")[0])
        self.assertTrue(answer_status("cancel_url", "https://checkout.example/cancel")[0])
        self.assertFalse(answer_status("allowedPaymentTypes", "VISA")[0])

    def test_workflow_prompt_does_not_default_to_sim(self) -> None:
        text = anet_to_vas_workflow()
        self.assertIn("unidentified", text)
        self.assertNotIn("Current focus: `SIM`", text)

    def test_published_skill_copies_match(self) -> None:
        source = ROOT / "skills" / "anet-to-vas-smb-move"
        for relative in (
            Path(".agents") / "skills" / "anet-to-vas-smb-move",
            Path(".claude") / "skills" / "anet-to-vas-smb-move",
            Path(".github") / "skills" / "anet-to-vas-smb-move",
        ):
            copy = ROOT / relative
            source_files = sorted(p.relative_to(source) for p in source.rglob("*.md"))
            copy_files = sorted(p.relative_to(copy) for p in copy.rglob("*.md"))
            self.assertEqual(source_files, copy_files, relative)
            for rel in source_files:
                self.assertEqual(
                    (source / rel).read_text(encoding="utf-8"),
                    (copy / rel).read_text(encoding="utf-8"),
                    f"{relative}/{rel}",
                )


if __name__ == "__main__":
    unittest.main()

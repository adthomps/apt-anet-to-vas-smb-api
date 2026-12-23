"""Post-update functional regressions from the review items 6-12."""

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

from anet_vas_smb_mcp.domain.manifest_audit import audit_manifests  # noqa: E402
from anet_vas_smb_mcp.domain.scan_rank import select_ranked_paths  # noqa: E402
from anet_vas_smb_mcp.server import (  # noqa: E402
    apply_file_writes,
    export_move_backlog,
    gather_anet_excerpts,
    get_auth_guidance,
)
from anet_vas_smb_mcp.services.session_store import clear_scans, get_scan, scan_count  # noqa: E402
from anet_vas_smb_mcp.tools.offline_tools import (  # noqa: E402
    inspect_uc_capture_context,
    map_anet_response_code,
    validate_request_payload,
)
from anet_vas_smb_mcp.utils.tool_result import tool_text  # noqa: E402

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
ARB_CIM_FILES = json.dumps(
    [
        {
            "path": "pay.js",
            "excerpt": "createTransactionRequest AUTH_CAPTURE amount 4.50",
        },
        {
            "path": "cim.js",
            "excerpt": "createCustomerProfileRequest customerProfileId paymentProfileId",
        },
        {
            "path": "arb.js",
            "excerpt": "ARBCreateSubscriptionRequest subscriptionId interval length unit",
        },
    ]
)


class GatherStructuredTests(unittest.TestCase):
    def tearDown(self) -> None:
        clear_scans()

    def test_async_gather_keeps_structured_fields_and_one_scan_id(self) -> None:
        clear_scans()
        before = scan_count()
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "pay.js").write_text("createTransactionRequest AUTH_CAPTURE\n", encoding="utf-8")
            result = asyncio.run(gather_anet_excerpts(source=tmp))
        structured = getattr(result, "structuredContent", None) or {}
        text = tool_text(result)
        self.assertEqual(structured.get("kind"), "gather")
        self.assertIn("scan_id", structured)
        self.assertIn("usable_files", structured)
        self.assertIn("secret_refusals", structured)
        ids = [line.split("`")[1] for line in text.splitlines() if line.startswith("- scan_id:")]
        self.assertEqual(len(set(ids)), 1)
        self.assertEqual(scan_count(), before + 1)
        record = get_scan(str(structured.get("scan_id") or ""))
        self.assertIsNotNone(record)
        self.assertTrue(record.facts)

    def test_refused_apply_does_not_keep_propose_fields(self) -> None:
        result = asyncio.run(
            apply_file_writes(
                proposals=json.dumps([{"path": "pay.js", "content": "const x = 1;\n"}]),
                files=SIM_FILES,
                answers=json.dumps({"product": "SIM"}),
                root=str(ROOT),
            )
        )
        structured = getattr(result, "structuredContent", None) or {}
        self.assertNotEqual(structured.get("kind"), "propose")
        self.assertNotIn("accepted", structured)


class BacklogPipelineTests(unittest.TestCase):
    def test_anet_api_cim_arb_emits_companion_tickets(self) -> None:
        text = tool_text(export_move_backlog(files=ARB_CIM_FILES))
        self.assertIn("server_charge", text)
        self.assertIn("cim_to_tms", text)
        self.assertIn("arb_to_subscriptions", text)
        self.assertIn("decommission", text)
        self.assertIn("Keep ARB until", text)

    def test_conflict_returns_refusal(self) -> None:
        text = tool_text(
            export_move_backlog(
                files=ARB_CIM_FILES,
                answers=json.dumps({"product": "SIM"}),
            )
        )
        self.assertIn("Identification conflict", text)
        self.assertNotIn("MOVE-01", text)


class OfflineEdgeTests(unittest.TestCase):
    def test_expired_capture_context(self) -> None:
        reply = inspect_uc_capture_context(json.dumps({"exp": 1000}), now=2000)
        self.assertIn("expired", reply)

    def test_live_capture_lookup_is_not_retired(self) -> None:
        reply = validate_request_payload("GET /pts/v2/captures/{id}", json.dumps({"id": "placeholder"}))
        self.assertNotIn("retired", reply.lower())

    def test_mle_envelope_has_no_findings(self) -> None:
        reply = validate_request_payload(
            "POST /pts/v2/payments",
            json.dumps({"encryptedRequest": "aaa.bbb.ccc.ddd.eee"}),
        )
        self.assertNotIn("## Findings", reply)
        self.assertIn("No catalog, origin, MLE, or secret findings", reply)

    def test_backticks_stay_quoted(self) -> None:
        reply = map_anet_response_code(avs="N`", cvv="M`")
        self.assertIn("`` N` ``", reply)
        self.assertIn("`` M` ``", reply)


class ScannerCapTests(unittest.TestCase):
    def test_manifests_do_not_starve_payment_file(self) -> None:
        rows = [{"path": f"pkg{i}/package.json", "score": 1} for i in range(50)]
        rows.append({"path": "src/payments/anet.js", "score": 80})
        chosen = {str(row["path"]) for row in select_ranked_paths(rows, 40)}
        self.assertIn("src/payments/anet.js", chosen)

    def test_locale_paypal_is_not_coexistence(self) -> None:
        audit = audit_manifests(
            [
                {"path": "package.json", "excerpt": '{"dependencies":{"authorizenet":"1.0.0"}}'},
                {"path": "locales/en.json", "excerpt": '{"pay":"PayPal"}'},
            ]
        )
        self.assertFalse(audit.get("coexistence_warning"))
        self.assertNotIn("PayPal", audit.get("other_gateways") or [])


class AliasValidationTests(unittest.TestCase):
    def test_auth_aliases_reach_handler(self) -> None:
        reply = tool_text(get_auth_guidance(mode="oauth"))
        self.assertNotIn("validation error", reply.lower())
        self.assertTrue(reply.strip())


if __name__ == "__main__":
    unittest.main()

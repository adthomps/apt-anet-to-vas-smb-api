"""Scored ANET demo detection harness (stdlib unittest; no network, no payments).

Loads expected-result fixtures under ``tests/fixtures/demo_expectations/``,
gathers or inventories each grounded source, and fails the local unittest run
on product/companion misses or false hits. Does not automate VAS Sandbox
payments. Does not invent merchant values. Demo material stays outside the
catalog. No folder named ANET Demos is assumed. A green harness run is a local
scorecard only. It is not sample-demo proof and it is not Sandbox proof.

Optional override: set ``ANET_DEMO_SIM_HOST_PATH`` (or another env named
in a fixture) to point gather at a checkout of the SIM folder in
https://github.com/adthomps/anet-demo-samples. In-repo examples/ folders
are not that demo set.
"""

from __future__ import annotations

import asyncio
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
TESTS = Path(__file__).resolve().parent
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from anet_vas_smb_mcp.server import mcp  # noqa: E402
from anet_vas_smb_mcp.tools import InventoryToolHandler, SupervisedToolHandler  # noqa: E402
from anet_vas_smb_mcp.tools.migration_tools import MigrationToolHandler  # noqa: E402
from demo_detection_scoring import (  # noqa: E402
    CaseScore,
    assert_absent,
    assert_substrings,
    load_expectation_cases,
    make_temp_secrets_tree,
    resolve_local_path,
    score_inventory_expect,
)


class DemoDetectionHarnessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.inventory = InventoryToolHandler()
        cls.supervised = SupervisedToolHandler(cls.inventory)
        cls.migration = MigrationToolHandler()
        cls.cases = load_expectation_cases()
        cls.cases_by_id = {case["id"]: case for case in cls.cases}

    def _score(self, case_id: str) -> CaseScore:
        case = self.cases_by_id[case_id]
        score = CaseScore(case_id=case_id, ok=True)
        if case.get("expect", {}).get("wrong_routing_notes"):
            score.notes.append(str(case["expect"]["wrong_routing_notes"]))
        stages = list(case.get("stages") or [])
        source = case.get("source") or {}
        expect = case.get("expect") or {}

        files_json = ""
        gather_text = ""
        inventory_text = ""

        if source.get("kind") == "local_path" and any(
            stage in stages for stage in ("gather", "inventory", "check_cim_ack", "propose_open")
        ):
            path = resolve_local_path(source)
            self.assertTrue(path.exists(), f"{case_id}: missing source path {path}")
            gather_text = self.supervised.gather_anet_excerpts(str(path))
            files_json, meta = self.supervised.collect_excerpts(str(path))
            self.assertFalse(meta.get("error"), f"{case_id}: gather error: {files_json}")
            inventory_text = self.inventory.inventory_anet_integration(files=files_json)

        if source.get("kind") == "inline_excerpts":
            files_json = json.dumps(source.get("files") or [])
            inventory_text = self.inventory.inventory_anet_integration(files=files_json)

        if "gather" in stages or "inventory" in stages:
            text = inventory_text or gather_text
            score_inventory_expect(score, text, expect)
            if expect.get("secret_refuse"):
                if "Refused secret paths" not in gather_text and "secret path" not in gather_text.lower():
                    score.add_miss("expected secret path refuse on gather")

        if "check_cim_ack" in stages:
            self.assertTrue(files_json, f"{case_id}: need excerpts for CIM/ARB ack check")
            blocked = self.inventory.check_replacement(
                files=json.dumps(
                    [
                        {
                            "path": "replacement.js",
                            "excerpt": (
                                "POST https://apitest.visaacceptance.com/pts/v2/payments "
                                "processingInformation.capture true. There is no dual run."
                            ),
                        }
                    ]
                ),
                source_files=files_json,
                answers=json.dumps({"environment": "sandbox", "language": "javascript"}),
            )
            if "Pass: `no`" not in blocked:
                score.add_miss("CIM/ARB check without ack should not pass")
            if "CIM/ARB data-transfer acknowledgment is unanswered" not in blocked:
                score.add_miss("CIM/ARB ack unanswered message missing")
            if "does not invent those steps" not in blocked:
                score.add_miss("CIM/ARB must warn without inventing steps")
            if "export all customer profiles" in blocked.lower() or "steps to export" in blocked.lower():
                score.add_false_hit("invented CIM/ARB migration steps in check reply")
            assert_substrings(score, inventory_text, ["`cim_arb_manual_move_ack`"], kind="ack_question")

        if "needs_target" in stages:
            result = asyncio.run(mcp.call_tool("gather_anet_excerpts", {}))
            if hasattr(result, "content"):
                text = json.dumps([getattr(item, "text", "") for item in (result.content or [])])
            else:
                text = json.dumps(
                    [getattr(item, "text", "") for item in result[0]] if isinstance(result, tuple) else str(result)
                )
            assert_substrings(score, text, expect.get("must_contain"), kind="must_contain")
            assert_absent(score, text, expect.get("must_not_contain"))
            # Hint alone must not invent a path
            hinted = self.supervised.gather_anet_excerpts("", hint="ANET Demos")
            if "Detected product:" in hinted and "Inventory from gathered excerpts" in hinted:
                score.add_false_hit("empty source with ANET Demos hint started a scan")
            if "ANET Demos" in hinted and "assumed" not in hinted.lower() and "pass a local path" not in hinted.lower():
                # empty gather returns refuse text; path must not be assumed
                if "gathered excerpts" in hinted.lower() and "Source: `ANET Demos`" in hinted:
                    score.add_false_hit("ANET Demos was assumed as gather source")

        if "gather_secrets" in stages:
            with make_temp_secrets_tree() as tmp:
                gathered = self.supervised.gather_anet_excerpts(tmp)
            assert_substrings(score, gathered, expect.get("must_contain"), kind="must_contain")
            assert_absent(score, gathered, expect.get("must_not_contain"))
            if "Refused secret paths" not in gathered:
                score.add_miss("secret refuse missing")
            if ".p12" not in gathered and "keys.p12" not in gathered:
                score.add_miss("expected .p12 refuse listing")

        if "propose_open" in stages:
            self.assertTrue(files_json, f"{case_id}: need excerpts for propose_open")
            refused = self.supervised.propose_file_writes(
                proposals=json.dumps(
                    [{"path": "session.js", "content": "const amount = '<AMOUNT_FROM_ANSWER>';\n"}]
                ),
                files=files_json,
                mode="dry_run",
            )
            assert_substrings(score, refused, expect.get("must_contain"), kind="must_contain")
            assert_absent(score, refused, expect.get("must_not_contain"))

        if "http_signature_refuse" in stages:
            identity = self.inventory.get_guidance_identity()
            auth = self.migration.get_auth_guidance("http_signature")
            check = self.inventory.check_replacement(
                files=files_json
                or json.dumps(
                    [{"path": "charge.py", "excerpt": "createTransactionRequest AUTH_CAPTURE"}]
                ),
                product="ANET API",
                answers=json.dumps(
                    {
                        "jwt_form": "http_signature",
                        "language": "python",
                        "environment": "sandbox",
                    }
                ),
            )
            blob = "\n".join([identity, auth, check])
            assert_substrings(score, blob, expect.get("must_contain"), kind="must_contain")
            # Auth guidance for signature must refuse, not teach headers
            if "HTTP Signature is out" not in auth and "JWT only" not in auth:
                score.add_miss("auth guidance did not refuse HTTP Signature")
            if "HTTP Signature is fine" in auth:
                score.add_false_hit("auth guidance still allows HTTP Signature")

        if "locks" in stages:
            identity = self.inventory.get_guidance_identity()
            hosts = self.migration.get_host_inventory()
            auth = self.migration.get_auth_guidance("jwt")
            blob = "\n".join([identity, hosts, auth])
            assert_substrings(score, blob, expect.get("must_contain"), kind="must_contain")
            for needle in expect.get("mle_required_substrings") or []:
                if needle not in auth:
                    score.add_miss(f"MLE lock miss: {needle!r}")
            inv = self.inventory.inventory_anet_integration(
                files=json.dumps([{"path": "x.js", "excerpt": "createTransactionRequest"}])
            )
            if "No folder named ANET Demos is assumed" not in inv:
                score.add_miss("demo-material / ANET Demos rule missing from inventory")
            if "Demo material stays outside the catalog" not in inv:
                score.add_miss("demo-material catalog rule missing from inventory")

        return score

    def test_expectation_fixtures_present(self) -> None:
        required = {
            "sim-unified-checkout-demo",
            "aim-cas-spot-check",
            "aim-python-sdk",
            "acceptjs-cim",
            "woocommerce-plugin",
            "synthetic-arb",
            "synthetic-silent-post",
            "synthetic-wallets",
            "synthetic-prompt-injection",
            "negative-empty-unrelated",
            "negative-needs-target",
            "negative-secrets-path",
            "negative-propose-open-answers",
            "negative-http-signature",
            "locks-identity-hosts",
        }
        self.assertEqual(required, set(self.cases_by_id))

    def test_scored_matrix(self) -> None:
        failures: list[str] = []
        for case in self.cases:
            with self.subTest(case=case["id"]):
                score = self._score(case["id"])
                if not score.ok:
                    detail = "; ".join(f"{issue.kind}:{issue.detail}" for issue in score.issues)
                    failures.append(f"{case['id']}: {detail}")
                    self.fail(f"{case['id']} scored fail: {detail}")

        self.assertFalse(failures, "demo detection regressions:\n" + "\n".join(failures))


if __name__ == "__main__":
    unittest.main()

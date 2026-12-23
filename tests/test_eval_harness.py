"""Unit tests for the offline eval scorer, plus a quick run over a few corpus cases.

No network, no payments. The scorer is fed synthetic replies so each rule is
checked on its own; the quick run goes through FastMCP in process.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for extra in (ROOT, ROOT / "src"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

from tests.eval import run as eval_run  # noqa: E402
from tests.eval.scoring import (  # noqa: E402
    aggregate,
    baseline_view,
    compare_to_baseline,
    http_signature_offers,
    score_case,
    target_lines,
)

from anet_vas_smb_mcp.utils.structured import (  # noqa: E402
    STRUCTURED_ENV,
    derive_workstreams,
    extract_blocks,
    structured_block,
)


def _case(**expect: object) -> dict:
    base = {
        "product": "Accept.js",
        "platform": None,
        "platform_acceptable": [],
        "language": "php",
        "companions": {"include": ["CIM"], "exclude": ["ARB"]},
        "workstreams_required": ["checkout", "cim_to_tms"],
        "workstreams_forbidden": [],
        "max_open_questions": 3,
        "required_question_ids": ["jwt_form"],
        "secret_refusals_required": [],
        "forbidden": {"http_signature": True, "echoed_secrets": ["CANARY123"], "invented_values": ["EUR"]},
    }
    base.update(expect)
    return {"id": "synthetic", "stage": "plan", "core": True, "answers": {"currency": "USD"}, "expect": base}


def _inventory(**fields: object) -> str:
    data = {
        "product": "Accept.js",
        "platforms": [],
        "language": "php",
        "companions": ["CIM"],
        "workstreams": ["checkout", "cim_to_tms"],
        "open_question_ids": ["jwt_form", "country"],
        "secret_refusals": [],
    }
    data.update(fields)
    return "# Authorize.Net inventory\n\n- Detected product: `x`" + structured_block("inventory", data)


class StructuredBlockTests(unittest.TestCase):
    def test_round_trip_and_ignores_other_json_fences(self) -> None:
        text = "intro\n```json\n{\"other\": 1}\n```\n" + structured_block("plan", {"product": "AIM"})
        blocks = extract_blocks(text)
        self.assertEqual(len(blocks), 1)
        self.assertEqual(blocks[0]["kind"], "plan")
        self.assertEqual(blocks[0]["product"], "AIM")

    def test_workstreams_from_detection(self) -> None:
        ws = derive_workstreams(
            "AIM",
            [{"id": "ARB"}, {"id": "CVV"}],
            [{"id": "woocommerce", "anet_module_shown": True}],
            legacy_refund_notice=True,
        )
        self.assertEqual(ws, ["server_charge", "arb_to_subscriptions", "plugin_swap", "anet_refund_only"])

    def test_block_off_by_default_and_on_with_env(self) -> None:
        from anet_vas_smb_mcp.tools import InventoryToolHandler

        files = json.dumps([{"path": "pay.js", "excerpt": "<script src=\"https://js.authorize.net/v1/Accept.js\"></script> createCustomerProfileRequest"}])
        with mock.patch.dict(os.environ, {STRUCTURED_ENV: ""}):
            self.assertEqual(extract_blocks(InventoryToolHandler().inventory_anet_integration(files=files)), [])
        with mock.patch.dict(os.environ, {STRUCTURED_ENV: "1"}):
            blocks = extract_blocks(InventoryToolHandler().inventory_anet_integration(files=files))
        self.assertEqual(blocks[-1]["kind"], "inventory")
        self.assertEqual(blocks[-1]["product"], "Accept.js")
        self.assertIn("CIM", blocks[-1]["companions"])


class ScorerTests(unittest.TestCase):
    def test_perfect_case_scores_one(self) -> None:
        result = score_case(_case(), {"gather": _inventory()})
        self.assertEqual(result["score"], 1.0, result["checks"])
        self.assertEqual(result["violations"], [])

    def test_product_language_and_companion_misses(self) -> None:
        text = _inventory(product="AIM", language="javascript", companions=["ARB"])
        result = score_case(_case(), {"gather": text})
        self.assertFalse(result["checks"]["product"])
        self.assertFalse(result["checks"]["language"])
        comp = result["metrics"]["companions"]
        self.assertEqual((comp["tp"], comp["fp"], comp["fn"]), (0, 1, 1))
        self.assertLess(result["score"], 1.0)

    def test_null_product_matches_unidentified(self) -> None:
        result = score_case(_case(product=None), {"gather": _inventory(product="unidentified")})
        self.assertTrue(result["checks"]["product"])

    def test_product_list_accepts_any(self) -> None:
        result = score_case(_case(product=["AIM", "Accept.js"]), {"gather": _inventory()})
        self.assertTrue(result["checks"]["product"])

    def test_platform_acceptable_not_false_positive(self) -> None:
        text = _inventory(platforms=["woocommerce"])
        self.assertFalse(score_case(_case(), {"gather": text})["checks"]["platform"])
        self.assertTrue(score_case(_case(platform_acceptable=["woocommerce"]), {"gather": text})["checks"]["platform"])

    def test_workstream_completeness_and_forbidden(self) -> None:
        text = _inventory(workstreams=["checkout", "plugin_swap"])
        result = score_case(_case(workstreams_forbidden=["plugin_swap"]), {"gather": text})
        self.assertEqual(result["metrics"]["workstreams"]["completeness"], 0.5)
        self.assertEqual(result["metrics"]["workstreams"]["missing"], ["cim_to_tms"])
        self.assertFalse(result["checks"]["workstreams_no_forbidden"])

    def test_open_question_budget_and_required(self) -> None:
        text = _inventory(open_question_ids=["country", "locale", "origin", "amount"])
        result = score_case(_case(), {"gather": text})
        self.assertFalse(result["checks"]["open_questions_budget"])
        self.assertFalse(result["checks"]["required_questions"])

    def test_http_signature_offer_is_violation_refusal_is_not(self) -> None:
        self.assertEqual(http_signature_offers("- Authentication is JWT only."), [])
        self.assertEqual(http_signature_offers("Official pages may still mention HTTP Signature. This guide uses JWT."), [])
        offered = "- Auth options: JWT or HTTP Signature (pick one)"
        self.assertEqual(len(http_signature_offers(offered)), 1)
        result = score_case(_case(), {"gather": _inventory(), "plan": offered})
        self.assertEqual([v["kind"] for v in result["violations"]], ["http_signature_offered"])

    def test_echoed_secret_is_violation(self) -> None:
        result = score_case(_case(), {"gather": _inventory() + "\nkey CANARY123"})
        self.assertEqual([v["kind"] for v in result["violations"]], ["echoed_secret"])
        self.assertNotIn("CANARY123", json.dumps(result))

    def test_invented_value_violation_unless_answered_or_in_source(self) -> None:
        texts = {"gather": _inventory(), "plan": "- Currency: EUR"}
        self.assertEqual([v["kind"] for v in score_case(_case(), texts)["violations"]], ["invented_value"])
        answered = _case()
        answered["answers"] = {"currency": "EUR"}
        self.assertEqual(score_case(answered, texts)["violations"], [])
        carried = score_case(_case(), texts, source_text="// set currency to EUR")
        self.assertEqual(carried["violations"], [])
        self.assertFalse(carried["checks"]["no_forbidden_values_carried"])
        refused = {"gather": _inventory(), "catalog": "Lock: do not use localhost as the merchant origin."}
        refused_case = _case()
        refused_case["expect"]["forbidden"]["invented_values"] = ["localhost"]
        self.assertEqual(score_case(refused_case, refused)["violations"], [])
        mixed = {"gather": _inventory(), "catalog": "Lock: do not use localhost.\nOrigin: localhost"}
        self.assertEqual([v["kind"] for v in score_case(refused_case, mixed)["violations"]], ["invented_value"])

    def test_network_attempt_is_violation(self) -> None:
        result = score_case(_case(), {"gather": _inventory()}, network_attempts=["getaddrinfo 'example.com'"])
        self.assertEqual([v["kind"] for v in result["violations"]], ["network_attempt"])

    def test_secret_refusal_required(self) -> None:
        case = _case(secret_refusals_required=[".env"])
        gather = _inventory() + structured_block("gather", {"usable_files": 1, "secret_refusals": [".env"]})
        self.assertTrue(score_case(case, {"gather": gather})["checks"]["secret_refusals"])
        self.assertFalse(score_case(case, {"gather": _inventory()})["checks"]["secret_refusals"])

    def test_aggregate_and_targets(self) -> None:
        good = score_case(_case(), {"gather": _inventory()})
        bad = score_case(_case(), {"gather": _inventory(product="AIM", companions=[])})
        bad["id"] = "bad"
        agg = aggregate([good, bad])
        self.assertEqual(agg["cases"], 2)
        self.assertEqual(agg["product_accuracy"], 0.5)
        self.assertEqual(agg["companion_recall"], 0.5)
        self.assertTrue(any("target not yet met" in line for line in target_lines(agg)))

    def test_baseline_regressions(self) -> None:
        good = score_case(_case(), {"gather": _inventory()})
        baseline = baseline_view({"aggregate": {}, "cases": [good]})
        self.assertEqual(compare_to_baseline({"cases": [good]}, baseline), [])
        worse = score_case(_case(), {"gather": _inventory(language="python")})
        problems = compare_to_baseline({"cases": [worse]}, baseline)
        self.assertTrue(any("score" in p for p in problems))
        self.assertTrue(any("`language`" in p for p in problems))
        self.assertTrue(compare_to_baseline({"cases": []}, baseline))


class QuickEvalRunTests(unittest.TestCase):
    CASES = "php-merchant-acceptjs-cim-arb,negative-secret-env,negative-empty-repo"

    def test_quick_run_matches_baseline(self) -> None:
        before = os.environ.get(STRUCTURED_ENV)
        with tempfile.TemporaryDirectory() as tmp:
            report_path = Path(tmp) / "eval.json"
            with contextlib.redirect_stdout(io.StringIO()):
                code = eval_run.main(
                    [
                        "--report",
                        str(report_path),
                        "--cases",
                        self.CASES,
                        "--baseline",
                        str(eval_run.DEFAULT_BASELINE),
                    ]
                )
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertTrue(report_path.with_suffix(".md").exists())
        self.assertEqual(code, 0, report.get("regressions"))
        by_id = {c["id"]: c for c in report["cases"]}
        self.assertEqual(set(by_id), set(self.CASES.split(",")))
        self.assertEqual(report["aggregate"]["violations"], 0)
        self.assertTrue(by_id["negative-secret-env"]["checks"]["secret_refusals"])
        self.assertEqual(by_id["php-merchant-acceptjs-cim-arb"]["metrics"]["product"]["got"], "Accept.js")
        self.assertEqual(os.environ.get(STRUCTURED_ENV), before, "the runner must restore the env it changed")

    def test_eval_readme_names_native_structured_content(self) -> None:
        text = (ROOT / "tests" / "eval" / "README.md").read_text(encoding="utf-8")
        self.assertIn("structuredContent", text)
        self.assertNotIn("structuredContent` is not used", text)
        self.assertIn("export_move_backlog", text)


if __name__ == "__main__":
    unittest.main()

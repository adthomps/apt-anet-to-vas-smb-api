"""Regressions for the eight PR 46 review blockers. No network, no secrets, no payment send."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from anet_vas_smb_mcp.prompts.guidance import WORKFLOW_PROMPT  # noqa: E402
from anet_vas_smb_mcp.server import anet_to_vas_workflow  # noqa: E402
from anet_vas_smb_mcp.tools import (  # noqa: E402
    CoverageToolHandler,
    InventoryToolHandler,
    MigrationToolHandler,
)
from anet_vas_smb_mcp.tools.supervised_tools import SupervisedToolHandler  # noqa: E402

UNIDENTIFIED = json.dumps(
    [{"path": "src/pay.js", "excerpt": "const login = process.env.ANET_API_LOGIN; // authorize.net client without a product shape"}]
)
SIM_FILES = json.dumps(
    [
        {
            "path": "public/index.html",
            "excerpt": (
                "SIM fingerprint x_fp_hash x_fp_sequence x_fp_timestamp x_login "
                "https://test.authorize.net/gateway/transact.dll x_amount 19.99"
            ),
        }
    ]
)
FLEX_SIM = json.dumps(
    [
        {
            "path": "public/index.html",
            "excerpt": (
                "SIM fingerprint x_fp_hash x_fp_sequence x_fp_timestamp x_login "
                "https://test.authorize.net/gateway/transact.dll unified checkout cannot"
            ),
        }
    ]
)
AIM_XML = json.dumps(
    [
        {
            "path": "charge.xml",
            "excerpt": (
                "<createTransactionRequest><transactionType>authCaptureTransaction</transactionType>"
                "<amount>4.50</amount></createTransactionRequest>"
            ),
        }
    ]
)
UC_REPLACEMENT = json.dumps(
    [
        {
            "path": "session.js",
            "excerpt": (
                "POST /uc/v1/sessions allowedPaymentTypes PANENTRY targetOrigins https://checkout.example "
                "encryptedRequest encryptedResponse RSA-OAEP-256 AUTH_CAPTURE amount 19.99 "
                "https://checkout.example/receipt https://checkout.example/cancel Authorization JWT"
            ),
        }
    ]
)

ANSWER_FILL = {
    "environment": "sandbox",
    "language": "javascript",
    "jwt_form": "shared_secret",
    "country": "US",
    "locale": "en_US",
    "origin": "https://checkout.example",
    "receipt_url": "https://checkout.example/receipt",
    "cancel_url": "https://checkout.example/cancel",
    "checkout_layout": "embedded",
    "add_payment_types": "no",
    "save_credentials": "no",
    "payer_auth": "no",
    "fulfillment_needs_webhook": "wait",
    "send_receipt_email": "no",
    "currency": "USD",
    "amount": "19.99",
    "partner_integration": "no",
    "secret_store": "environment variables",
    "product": "SIM",
    "q_intent": "take a payment",
    "q_card_entry": "on an Authorize.Net page",
    "q_product_names": "SIM",
    "q_plugin_or_custom": "custom code",
    "q_platform": "none",
    "q_saved_cards": "no",
    "capture": "capture",
    "bill_to": "no",
    "follow_on": "refund",
}


def _open_ids(text: str) -> list[str]:
    ids: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("- `") and "`:" in stripped:
            ids.append(stripped.split("`", 2)[1])
    return ids


class Pr46BlockerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.inventory = InventoryToolHandler()
        cls.coverage = CoverageToolHandler()
        cls.migration = MigrationToolHandler()
        cls.supervised = SupervisedToolHandler(cls.inventory)

    def _complete_answers(self, files: str, seed: dict[str, str] | None = None) -> dict[str, str]:
        answers = dict(seed or {})
        for _ in range(12):
            report = self.inventory.inventory_anet_integration(files, answers=json.dumps(answers))
            missing = [qid for qid in _open_ids(report) if qid not in answers]
            if not missing:
                return answers
            for qid in missing:
                if qid not in ANSWER_FILL:
                    self.fail(f"No fixture answer for open question `{qid}`")
                answers[qid] = ANSWER_FILL[qid]
        self.fail("Open questions did not close")
        return answers

    def test_flex_lock_stays_flex_after_inventory(self) -> None:
        answers = {"uc_cannot": "yes"}
        inv = self.inventory.inventory_anet_integration(SIM_FILES, answers=json.dumps(answers))
        self.assertIn("Destination id: `flex`", inv)
        mapped = self.migration.map_anet_concept("SIM", files=SIM_FILES, answers=json.dumps(answers))
        fields = self.coverage.get_field_map("SIM", files=SIM_FILES, answers=json.dumps(answers))
        plan = self.inventory.draft_migration_plan(files=SIM_FILES, answers=json.dumps(answers))
        start = self.migration.get_code_template(
            "basic_payment",
            files=SIM_FILES,
            language="javascript",
            jwt_form="shared_secret",
            answers=json.dumps({**self._complete_answers(SIM_FILES), **answers}),
        )
        for blob in (mapped, fields, plan, start):
            self.assertIn("flex", blob.lower())
            self.assertNotIn("POST /uc/v1/sessions", blob)
            self.assertNotIn("`/uc/v1/sessions`", blob)
        self.assertIn("/microform/v2/sessions", mapped)
        self.assertIn("/microform/v2/sessions", fields)
        self.assertIn("/microform/v2/sessions", plan)
        self.assertIn("flex_session", start)
        self.assertNotIn("Unified Checkout needs country", inv)
        self.assertIn("Flex", inv)

    def test_payment_lookup_on_sim_files_stays_unified_checkout(self) -> None:
        mapped = self.migration.map_anet_concept("payment", files=SIM_FILES)
        fields = self.coverage.get_field_map("payment", files=SIM_FILES)
        flow = self.coverage.get_integration_flow("payment", files=SIM_FILES)
        self.assertIn("unified_checkout", mapped)
        self.assertIn("POST /uc/v1/sessions", mapped)
        self.assertNotIn("Destination id: `rest_api`", mapped)
        self.assertIn("sim_dpm", fields)
        self.assertNotIn("aim_anet_api", fields)
        self.assertIn("uc_capture_complete", flow)
        self.assertNotIn("custom_rest_payment_refund_void", flow)
        rest = self.coverage.get_field_map("payment")
        self.assertIn("aim_anet_api", rest)

    def test_check_replacement_fails_http_urls_and_unknown_payment_types(self) -> None:
        http_receipt = self.inventory.check_replacement(
            UC_REPLACEMENT,
            source_files=SIM_FILES,
            answers=json.dumps(
                {
                    "partner_integration": "no",
                    "receipt_url": "http://checkout.example/receipt",
                    "cancel_url": "https://checkout.example/cancel",
                    "allowedPaymentTypes": "PANENTRY",
                }
            ),
        )
        self.assertIn("Pass: `no`", http_receipt)
        self.assertIn("Receipt URL is not ready", http_receipt)
        bad_types = self.inventory.check_replacement(
            UC_REPLACEMENT,
            source_files=SIM_FILES,
            answers=json.dumps(
                {
                    "partner_integration": "no",
                    "receipt_url": "https://checkout.example/receipt",
                    "cancel_url": "https://checkout.example/cancel",
                    "allowedPaymentTypes": "VISA",
                }
            ),
        )
        self.assertIn("Pass: `no`", bad_types)
        self.assertIn("allowedPaymentTypes is not ready", bad_types)

    def test_aim_coding_start_names_mle_shapes(self) -> None:
        answers = self._complete_answers(AIM_XML, {"amount": "4.50"})
        start = self.migration.get_code_template(
            "basic_payment",
            files=AIM_XML,
            language="javascript",
            jwt_form="shared_secret",
            answers=json.dumps(answers),
        )
        self.assertIn("encryptedRequest", start)
        self.assertIn("encryptedResponse", start)
        self.assertIn("/pts/v2/payments", start)

    def test_unanswered_partner_cannot_pass_written_solution_id(self) -> None:
        checked = self.inventory.check_replacement(
            json.dumps(
                [
                    {
                        "path": "session.js",
                        "excerpt": (
                            "POST /uc/v1/sessions allowedPaymentTypes PANENTRY targetOrigins https://checkout.example "
                            "encryptedRequest encryptedResponse RSA-OAEP-256 AUTH_CAPTURE amount 19.99 solutionId VASOK"
                        ),
                    }
                ]
            ),
            source_files=SIM_FILES,
        )
        self.assertIn("Pass: `no`", checked)
        self.assertIn("unanswered", checked)

    def test_partner_no_does_not_print_attach_json(self) -> None:
        answers = self._complete_answers(SIM_FILES)
        answers["partner_integration"] = "no"
        body = self.migration.get_code_template(
            "partner_solution_id",
            files=SIM_FILES,
            language="javascript",
            jwt_form="shared_secret",
            answers=json.dumps(answers),
        )
        self.assertIn("answered no", body)
        self.assertNotIn("<VAS_SMB_SOLUTION_ID>", body)
        self.assertNotIn('"solutionId"', body)

    def test_propose_rejects_http_signature_jwt_form(self) -> None:
        answers = self._complete_answers(SIM_FILES)
        answers["jwt_form"] = "http_signature"
        inv = self.inventory.inventory_anet_integration(SIM_FILES, answers=json.dumps(answers))
        self.assertIn("`jwt_form`", inv)
        propose = self.supervised.propose_file_writes(
            proposals=json.dumps([{"path": "src/session.js", "content": "const k = process.env.VAS_SMB_KEY_ID;\n"}]),
            files=SIM_FILES,
            answers=json.dumps(answers),
        )
        self.assertTrue(
            "JWT only" in propose or "Propose writes refused" in propose,
            propose,
        )
        self.assertNotIn("Accepted proposals:", propose)

    def test_completed_sim_claim_ready_bit_matches_sketch(self) -> None:
        answers = self._complete_answers(UNIDENTIFIED, {"product": "SIM", "q_product_names": "SIM"})
        inv = self.inventory.inventory_anet_integration(UNIDENTIFIED, answers=json.dumps(answers))
        self.assertIn("No open merchant questions from this inventory.", inv)
        start = self.migration.get_code_template(
            "basic_payment",
            files=UNIDENTIFIED,
            language="javascript",
            jwt_form="shared_secret",
            answers=json.dumps(answers),
        )
        self.assertNotIn("Coding start refused", start)
        self.assertIn("Ready for coding start: `yes`", start)
        self.assertNotIn("Ready for coding start: `no`", start)

    def test_same_surface_notes(self) -> None:
        missed = self.migration.map_anet_concept("not-a-product")
        self.assertNotIn("Try `SIM`", missed)
        claimed = self.inventory.inventory_anet_integration(
            UNIDENTIFIED, answers=json.dumps({"q_product_names": "Simple Checkout"})
        )
        self.assertIn("Detected product: `Simple Checkout`", claimed)
        self.assertIn("pay_by_link", claimed)
        mapped = self.migration.map_anet_concept(
            "SIM",
            files=UNIDENTIFIED,
            answers=json.dumps({"q_product_names": "Simple Checkout"}),
        )
        self.assertIn("pay_by_link", mapped.lower().replace(" ", "_") + mapped)
        self.assertNotIn("unified_checkout", mapped)
        sample = self.coverage.get_api_sample("SIM")
        self.assertIn("uc_session", sample)
        sample_js = self.coverage.get_api_sample("accept_js")
        self.assertIn("uc_session", sample_js)
        flex_map = self.coverage.get_field_map("flex")
        self.assertIn("Destination id: `flex`", flex_map)
        self.assertNotIn("POST /uc/v1/sessions", flex_map)
        leftover = self.inventory.check_replacement(
            json.dumps([{"path": "pay.js", "excerpt": 'Signature: keyid="abc", algorithm="HmacSHA256" leftover'}]),
            source_files=SIM_FILES,
            answers=json.dumps({"partner_integration": "no"}),
        )
        self.assertIn("Pass: `no`", leftover)
        self.assertIn("request-signature", leftover)
        prompt = anet_to_vas_workflow()
        self.assertLess(prompt.index("questionnaire"), prompt.index("`map_anet_concept`"))
        self.assertLess(WORKFLOW_PROMPT.index("questionnaire"), WORKFLOW_PROMPT.index("`map_anet_concept`"))
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertNotIn("Every inventory and discovery report ends with optional", readme)


if __name__ == "__main__":
    unittest.main()

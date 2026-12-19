"""Shared ready answers: one answer set, omit clientVersion, fail bad claims and origins.

Stdlib unittest. No network, no secrets.
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from anet_vas_smb_mcp.tools import (  # noqa: E402
    CoverageToolHandler,
    InventoryToolHandler,
    MigrationToolHandler,
)
from anet_vas_smb_mcp.utils.catalog import (  # noqa: E402
    load_api_catalog,
    load_catalog_endpoints,
    load_guidance_catalog,
    load_move_catalog,
)
from anet_vas_smb_mcp.utils.ready_answers import (  # noqa: E402
    normalize_client_version,
    normalize_locale,
    normalize_origin,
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
READY_ANSWERS = {
    "country": "US",
    "locale": "en_US",
    "origin": "https://checkout.example",
    "receipt_url": "https://checkout.example/receipt",
    "cancel_url": "https://checkout.example/cancel",
    "add_payment_types": "no",
    "collect_billing": "no",
    "collect_shipping": "no",
    "collect_email": "no",
    "save_credentials": "no",
    "payer_auth": "no",
    "fraud": "no",
    "fulfillment_needs_webhook": "wait",
    "send_receipt_email": "no",
    "language": "javascript",
    "partner_integration": "no",
    "secret_store": "process environment variables",
    "environment": "sandbox",
    "jwt_form": "shared_secret",
}


class ReadyAnswerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        load_api_catalog.cache_clear()
        load_guidance_catalog.cache_clear()
        load_move_catalog.cache_clear()
        load_catalog_endpoints.cache_clear()
        cls.inventory = InventoryToolHandler()
        cls.migration = MigrationToolHandler()
        cls.coverage = CoverageToolHandler()

    def test_normalizers(self) -> None:
        self.assertEqual(normalize_client_version(""), ("omit", "omit"))
        self.assertEqual(normalize_client_version("1.0"), ("pin", "1.0"))
        self.assertEqual(normalize_client_version("1"), ("pin", "1"))
        self.assertEqual(normalize_client_version("exclude")[0], "invalid")
        self.assertEqual(normalize_locale("English")[0], "invalid")
        self.assertEqual(normalize_locale("en_US"), ("ok", "en_US"))
        self.assertEqual(normalize_origin("https://localhost")[0], "ok")
        self.assertEqual(normalize_origin("https://127.0.0.1")[0], "invalid")
        self.assertEqual(normalize_origin("http://checkout.example")[0], "invalid")
        self.assertEqual(normalize_origin("runtime")[0], "runtime")

    def test_plan_catalog_and_template_share_ready_bit(self) -> None:
        unanswered = self.inventory.draft_migration_plan(files=SIM_FILES)
        self.assertIn("Replacement ready: `no`", unanswered)
        self.assertNotIn("`client_version`", unanswered)
        self.assertIn("Omit clientVersion by default", unanswered)

        ready_answers = dict(READY_ANSWERS)
        plan = self.inventory.draft_migration_plan(
            files=SIM_FILES,
            jwt_form="shared_secret",
            answers=json.dumps(ready_answers),
        )
        catalog = self.coverage.get_catalog_endpoint(
            "uc_session",
            answers=json.dumps(
                {
                    "country": "US",
                    "locale": "en_US",
                    "origin": "https://checkout.example",
                    "allowedPaymentTypes": ["PANENTRY"],
                    "amount": "1.00",
                    "currency": "USD",
                }
            ),
        )
        template = self.migration.get_code_template(
            "uc_session",
            "node",
            files=SIM_FILES,
            answers=json.dumps(ready_answers),
            jwt_form="shared_secret",
        )
        self.assertIn("Replacement ready: `yes`", plan)
        self.assertIn("Ready for coding start: `yes`", catalog)
        self.assertIn("Ready for coding start: `yes`", template)
        self.assertIn("clientVersion `omit`", plan)
        self.assertIn("clientVersion: omit by default", catalog)

        english = dict(ready_answers)
        english["locale"] = "English"
        english_plan = self.inventory.draft_migration_plan(
            files=SIM_FILES, jwt_form="shared_secret", answers=json.dumps(english)
        )
        english_catalog = self.coverage.get_catalog_endpoint(
            "uc_session",
            answers=json.dumps(
                {
                    "country": "US",
                    "locale": "English",
                    "origin": "https://checkout.example",
                    "allowedPaymentTypes": ["PANENTRY"],
                    "amount": "1.00",
                    "currency": "USD",
                }
            ),
        )
        self.assertIn("Replacement ready: `no`", english_plan)
        self.assertIn("not a locale tag", english_plan)
        self.assertNotIn("- locale: English", english_plan)
        self.assertIn("Ready for coding start: `no`", english_catalog)

        excluded = dict(ready_answers)
        excluded["client_version"] = "exclude"
        excluded_plan = self.inventory.draft_migration_plan(
            files=SIM_FILES, jwt_form="shared_secret", answers=json.dumps(excluded)
        )
        self.assertIn("Replacement ready: `no`", excluded_plan)
        self.assertIn("`client_version`", excluded_plan)

    def test_auth_teaches_claim_bindings(self) -> None:
        auth = self.migration.get_auth_guidance("shared_secret")
        self.assertIn("Sandbox Org ID is the JWT `iss`", auth)
        self.assertIn("Sandbox Key ID is the JWT `kid`", auth)
        self.assertIn("request-method", auth)
        self.assertIn("Digest matches the exact request body", auth)
        self.assertIn("P12 file is not the PEM", auth)
        self.assertIn("March 1, 2027", auth)
        self.assertIn("plain Sandbox 201", auth)

    def test_check_replacement_fails_claim_origin_anet_and_mle_lock(self) -> None:
        base = (
            "POST https://apitest.visaacceptance.com/uc/v1/sessions "
            "allowedPaymentTypes country locale "
            "targetOrigins https://checkout.example amount 1.00 "
            "encryptedRequest encryptedResponse RSA-OAEP-256 "
            "processingInformation.capture true AUTH_CAPTURE "
            "https://checkout.example/receipt https://checkout.example/cancel "
            "There is no dual run."
        )
        answers = json.dumps(
            {
                "amount": "1.00",
                "origin": "https://checkout.example",
                "receipt_url": "https://checkout.example/receipt",
                "cancel_url": "https://checkout.example/cancel",
            }
        )
        ok = self.inventory.check_replacement(
            files=json.dumps([{"path": "session.js", "excerpt": base}]),
            product="SIM",
            source_files=SIM_FILES,
            answers=answers,
        )
        self.assertIn("No replacement flags", ok)

        cases = {
            "uppercase": base + ' "request-method": "POST"',
            "inverted": base + " iss is the key id and kid is the Org ID",
            "digest": base + " digest does not match the exact body",
            "http_origin": base.replace("https://checkout.example amount", "http://checkout.example amount"),
            "ip_origin": base.replace("https://checkout.example amount", "https://127.0.0.1 amount"),
            "anet": base + " leftover charge still posts to https://test.authorize.net/gateway/transact.dll",
            "mle": base + " MLE is optional after a plain Sandbox 201",
        }
        needles = {
            "uppercase": "request-method is uppercase",
            "inverted": "claims are inverted",
            "digest": "digest does not match",
            "http_origin": "not a usable https hostname",
            "ip_origin": "not a usable https hostname",
            "anet": "Authorize.Net",
            "mle": "MLE treatment disagrees with the lock",
        }
        for name, excerpt in cases.items():
            with self.subTest(name=name):
                result = self.inventory.check_replacement(
                    files=json.dumps([{"path": "session.js", "excerpt": excerpt}]),
                    product="SIM",
                    source_files=SIM_FILES,
                    answers=answers,
                )
                self.assertIn("Pass: `no`", result, result)
                self.assertIn(needles[name], result, result)


if __name__ == "__main__":
    unittest.main()

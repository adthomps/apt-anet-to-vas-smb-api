"""Direct eCheck / ACH detection and debit lock.

Stdlib unittest. No network, no secrets, no live payment call.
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

ECHECK_FILES = json.dumps(
    [
        {
            "path": "charge.json",
            "excerpt": (
                '{"createTransactionRequest":{"transactionRequest":{"transactionType":"authCaptureTransaction",'
                '"payment":{"bankAccount":{"accountType":"checking","routingNumber":"<ROUTING>",'
                '"accountNumber":"<ACCOUNT>","nameOnAccount":"<NAME>"}},"echeck":true}}}'
            ),
        }
    ]
)
CARD_FILES = json.dumps(
    [
        {
            "path": "charge.json",
            "excerpt": (
                '{"createTransactionRequest":{"transactionRequest":{"transactionType":"authCaptureTransaction",'
                '"payment":{"creditCard":{"cardNumber":"<PAN>","expirationDate":"<EXP>"}}}}}'
            ),
        }
    ]
)
HOSTED_ECHECK_FILES = json.dumps(
    [
        {
            "path": "hosted.js",
            "excerpt": "getHostedPaymentPageRequest hostedPaymentSettings showBankAccount echeck",
        }
    ]
)
AIM_ECHECK_FILES = json.dumps(
    [
        {
            "path": "aim.php",
            "excerpt": (
                "https://test.authorize.net/gateway/transact.dll x_tran_key "
                "x_bank_aba_code x_bank_acct_num x_echeck_type WEB"
            ),
        }
    ]
)


class EcheckAchDetectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        load_api_catalog.cache_clear()
        load_guidance_catalog.cache_clear()
        load_catalog_endpoints.cache_clear()
        load_move_catalog.cache_clear()
        cls.inventory = InventoryToolHandler()
        cls.coverage = CoverageToolHandler()
        cls.migration = MigrationToolHandler()

    def test_direct_echeck_names_companion_and_debit_path(self) -> None:
        inventory = self.inventory.inventory_anet_integration(ECHECK_FILES)
        self.assertIn("Detected product: `ANET API`", inventory)
        self.assertIn("Destination id: `rest_api`", inventory)
        self.assertIn("`eCheck`", inventory)
        self.assertIn("bankAccount", inventory)
        self.assertIn("payment type check", inventory)
        self.assertIn("not a card sale", inventory)
        self.assertNotIn("(none shown from code signals)", inventory)
        self.assertIn("`jwt_form`", inventory)
        self.assertIn("`amount`", inventory)
        self.assertIn("`currency`", inventory)
        self.assertNotIn("USD", inventory.split("## Open questions", 1)[-1])

        catalog = self.coverage.get_catalog_endpoint("POST /pts/v2/payments", files=ECHECK_FILES)
        self.assertIn("Endpoint id: `echeck_debit`", catalog)
        self.assertIn("paymentInformation.paymentType.name", catalog)
        self.assertIn("check", catalog)
        self.assertNotIn("Endpoint id: `payment_sale`", catalog)

        plan = self.inventory.draft_migration_plan(files=ECHECK_FILES)
        self.assertIn("`eCheck`", plan)
        self.assertIn("payment type check", plan)
        self.assertIn("`echeck_debit`", plan)
        self.assertIn("PENDING", plan)
        self.assertNotIn("processingInformation.capture true", plan)
        self.assertIn("Replacement ready: `no`", plan)

        mapped = self.migration.map_anet_concept("ACH", files=ECHECK_FILES)
        self.assertIn("POST /pts/v2/payments", mapped)
        field_map = self.coverage.get_field_map("echeck", files=ECHECK_FILES)
        self.assertIn("direct eCheck debit", field_map)

    def test_card_anet_api_stays_card_sale(self) -> None:
        inventory = self.inventory.inventory_anet_integration(CARD_FILES)
        self.assertIn("Detected product: `ANET API`", inventory)
        self.assertNotIn("`eCheck`", inventory)
        catalog = self.coverage.get_catalog_endpoint("POST /pts/v2/payments", files=CARD_FILES)
        self.assertIn("Endpoint id: `payment_sale`", catalog)
        self.assertNotIn("Endpoint id: `echeck_debit`", catalog)

    def test_hosted_echeck_stays_unified_checkout_check(self) -> None:
        inventory = self.inventory.inventory_anet_integration(HOSTED_ECHECK_FILES)
        self.assertIn("Detected product: `Accept Hosted`", inventory)
        self.assertIn("Destination id: `unified_checkout`", inventory)
        self.assertIn("`eCheck`", inventory)
        self.assertIn("Unified Checkout CHECK", inventory)
        catalog = self.coverage.get_catalog_endpoint("POST /pts/v2/payments", files=HOSTED_ECHECK_FILES)
        self.assertIn("uc_session", catalog)
        self.assertNotIn("Endpoint id: `payment_sale`", catalog)
        self.assertNotIn("Endpoint id: `echeck_debit`", catalog)

    def test_aim_bank_fields_name_echeck_companion(self) -> None:
        inventory = self.inventory.inventory_anet_integration(AIM_ECHECK_FILES)
        self.assertIn("Detected product: `AIM`", inventory)
        self.assertIn("Destination id: `rest_api`", inventory)
        self.assertIn("`eCheck`", inventory)
        self.assertIn("x_bank_aba_code", inventory)
        catalog = self.coverage.get_catalog_endpoint("POST /pts/v2/payments", files=AIM_ECHECK_FILES)
        self.assertIn("Endpoint id: `echeck_debit`", catalog)

    def test_card_replacement_fails_echeck_check(self) -> None:
        answers = json.dumps(
            {
                "jwt_form": "shared_secret",
                "language": "python",
                "environment": "sandbox",
                "amount": "10.00",
                "currency": "USD",
            }
        )
        replacement = json.dumps(
            [
                {
                    "path": "charge.py",
                    "excerpt": (
                        "POST /pts/v2/payments encryptedRequest encryptedResponse RSA-OAEP-256 "
                        'paymentInformation.card AUTH_CAPTURE'
                    ),
                }
            ]
        )
        result = self.inventory.check_replacement(
            files=replacement,
            source_files=ECHECK_FILES,
            answers=answers,
        )
        self.assertIn("Pass: `no`", result)
        self.assertIn("payment type check", result)

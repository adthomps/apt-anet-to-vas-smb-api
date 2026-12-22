"""Phase 5 offline validators, response-code map, and move templates."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from tests.start_answers import SIM_START  # noqa: E402

from anet_vas_smb_mcp.server import mcp as _mcp  # noqa: E402, F401
from anet_vas_smb_mcp.tools.migration_tools import MigrationToolHandler  # noqa: E402
from anet_vas_smb_mcp.tools.offline_tools import (  # noqa: E402
    inspect_jwt_structure,
    inspect_uc_capture_context,
    map_anet_response_code,
    validate_request_payload,
)


class PayloadCheckTests(unittest.TestCase):
    def test_missing_required_and_http_origin(self) -> None:
        reply = validate_request_payload(
            "POST /uc/v1/sessions",
            json.dumps({"targetOrigins": ["http://shop.example"]}),
        )
        self.assertIn("Missing required property", reply)
        self.assertIn("https page origin", reply)
        self.assertIn("does not send a payment", reply)

    def test_retired_path_is_flagged(self) -> None:
        reply = validate_request_payload(
            "POST /pts/v2/captures/{id}/refunds",
            json.dumps({"placeholder": "VAS_SMB_VALUE"}),
        )
        self.assertIn("retired", reply.lower())

    def test_secret_payload_is_refused(self) -> None:
        reply = validate_request_payload(
            "POST /pts/v2/payments",
            json.dumps({"secretKey": "super-secret-value-123456"}),
        )
        self.assertIn("Check refused", reply)
        self.assertNotIn("super-secret-value-123456", reply)


class JwtInspectTests(unittest.TestCase):
    def test_common_401_causes(self) -> None:
        header = json.dumps({"alg": "HS256", "kid": "placeholder"})
        claims = json.dumps(
            {
                "iat": 100,
                "exp": 400,
                "request-method": "GET",
                "request-host": "api.visaacceptance.com",
                "request-resource-path": "/reporting/v3/report-definitions",
                "v-c-jwt-version": "1",
                "iss": "merchant_a",
                "v-c-merchant-id": "merchant_b",
                "digest": "SHA-256=abc",
            }
        )
        reply = inspect_jwt_structure(
            header, claims, method="GET", path="/reporting/v3/report-definitions", environment="sandbox"
        )
        self.assertIn("greater than 120", reply)
        self.assertIn("lowercase", reply)
        self.assertIn("v-c-jwt-version", reply)
        self.assertIn("apitest.visaacceptance.com", reply)
        self.assertIn("digest", reply)
        self.assertIn("do not match", reply)

    def test_compact_jwt_is_refused(self) -> None:
        reply = inspect_jwt_structure("aaa.bbb.ccc", "{}", method="GET", path="/x")
        self.assertIn("Check refused", reply)
        self.assertIn("signature", reply)


class CaptureContextTests(unittest.TestCase):
    def test_origin_mismatch(self) -> None:
        claims = {
            "exp": 9999999999,
            "ctx": [
                {
                    "data": {
                        "targetOrigins": ["https://shop.example"],
                        "allowedPaymentTypes": ["PANENTRY"],
                        "clientLibraryIntegrity": "sha256-placeholder",
                    }
                }
            ],
        }
        reply = inspect_uc_capture_context(json.dumps(claims), expected_origin="https://other.example")
        self.assertIn("not in targetOrigins", reply)
        self.assertIn("does not send a payment", reply)


class ResponseMapTests(unittest.TestCase):
    def test_response_avs_cvv_echeck(self) -> None:
        reply = map_anet_response_code(code="2", avs="N", cvv="M", echeck_code="R01")
        self.assertIn("DECLINED", reply)
        self.assertIn("processorInformation.avs.code", reply)
        self.assertIn("cardVerification.resultCode", reply)
        self.assertIn("Insufficient funds", reply)


class TemplateTests(unittest.TestCase):
    def test_new_templates_are_placeholders(self) -> None:
        handler = MigrationToolHandler()
        answers = json.dumps(SIM_START)
        for name in (
            "webhook_verifier",
            "anet_refund_only_guard",
            "cim_to_tms",
            "arb_to_subscriptions",
            "mle_middleware",
            "db_id_migration",
            "sandbox_smoke_script",
        ):
            reply = handler.get_code_template(name, language="python", answers=answers, jwt_form="shared_secret")
            self.assertIn(name, reply, msg=reply[:200])
            self.assertIn("does not send a payment", reply)
            self.assertNotIn("HTTP Signature", reply)


if __name__ == "__main__":
    unittest.main()

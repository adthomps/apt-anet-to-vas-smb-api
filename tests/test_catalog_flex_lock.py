"""Catalog and Flex lookups stay on the hosted lock without a merchant pick.

Stdlib unittest. No network, no secrets, no payment send.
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

from anet_vas_smb_mcp.server import get_catalog_endpoint as server_catalog  # noqa: E402
from anet_vas_smb_mcp.server import get_integration_flow as server_flow  # noqa: E402
from anet_vas_smb_mcp.server import inventory_anet_integration  # noqa: E402
from anet_vas_smb_mcp.services.session_store import clear_scans  # noqa: E402
from anet_vas_smb_mcp.tools.catalog_endpoint import get_catalog_endpoint  # noqa: E402
from anet_vas_smb_mcp.tools.coverage_tools import CoverageToolHandler  # noqa: E402
from anet_vas_smb_mcp.utils.tool_result import tool_text  # noqa: E402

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
AIM_FILES = json.dumps(
    [
        {
            "path": "charge.py",
            "excerpt": (
                "AIM x_tran_key x_type AUTH_CAPTURE x_amount 12.50 x_currency_code USD "
                "https://secure.authorize.net/gateway/transact.dll"
            ),
        }
    ]
)
FLEX_ANSWERS = json.dumps({"uc_cannot": "yes"})


class CatalogFlexLockTests(unittest.TestCase):
    def setUp(self) -> None:
        clear_scans()
        self.coverage = CoverageToolHandler()

    def test_flex_flow_without_files_is_refused(self) -> None:
        flow = self.coverage.get_integration_flow("flex", "sandbox")
        self.assertIn("Flow refused", flow)
        self.assertIn("scan_id", flow)
        self.assertNotIn("/microform/v2/sessions", flow)
        self.assertNotIn("flex_token_payment", flow)
        self.assertIn("Do not ask the merchant to pick destination", flow)

    def test_payments_catalog_without_files_is_refused(self) -> None:
        catalog = get_catalog_endpoint("POST /pts/v2/payments")
        self.assertIn("Catalog endpoint refused", catalog)
        self.assertIn("scan_id", catalog)
        self.assertNotIn("matches more than one named endpoint", catalog)
        self.assertNotIn("`payment_sale`", catalog)
        self.assertNotIn("`payment_token`", catalog)
        self.assertNotIn("`echeck_debit`", catalog)
        self.assertIn("Do not ask the merchant to pick destination", catalog)

    def test_flex_catalog_without_files_is_refused(self) -> None:
        catalog = get_catalog_endpoint("flex_session")
        self.assertIn("Catalog endpoint refused", catalog)
        self.assertNotIn("/microform/v2/sessions", catalog)
        self.assertIn("Do not ask the merchant to pick destination", catalog)

    def test_sim_files_keep_hosted_lock(self) -> None:
        flow = self.coverage.get_integration_flow("flex", "sandbox", files=SIM_FILES)
        self.assertIn("Flow refused", flow)
        self.assertIn("Unified Checkout", flow)
        self.assertNotIn("/microform/v2/sessions", flow)
        catalog = get_catalog_endpoint("POST /pts/v2/payments", files=SIM_FILES)
        self.assertIn("Endpoint id: `uc_session`", catalog)
        self.assertIn("/uc/v1/sessions", catalog)
        self.assertNotIn("Endpoint id: `payment_sale`", catalog)

    def test_sim_scan_id_keeps_hosted_lock(self) -> None:
        inventory = tool_text(inventory_anet_integration(files=SIM_FILES))
        scan_id = inventory.split("scan_id: `", 1)[1].split("`", 1)[0]
        flow = tool_text(server_flow("flex", scan_id=scan_id))
        self.assertIn("Flow refused", flow)
        self.assertIn("Unified Checkout", flow)
        catalog = tool_text(server_catalog("POST /pts/v2/payments", scan_id=scan_id))
        self.assertIn("Endpoint id: `uc_session`", catalog)
        self.assertNotIn("matches more than one named endpoint", catalog)

    def test_aim_files_keep_payments_sale(self) -> None:
        catalog = get_catalog_endpoint("POST /pts/v2/payments", files=AIM_FILES)
        self.assertIn("Endpoint id: `payment_sale`", catalog)
        flow = self.coverage.get_integration_flow("flex", "sandbox", files=AIM_FILES)
        self.assertIn("Flow refused", flow)
        self.assertNotIn("/microform/v2/sessions", flow)

    def test_flex_lock_allows_flex_when_uc_cannot(self) -> None:
        flow = self.coverage.get_integration_flow(
            "flex", "sandbox", files=SIM_FILES, answers=FLEX_ANSWERS
        )
        self.assertIn("/microform/v2/sessions", flow)
        self.assertNotIn("Flow refused", flow)
        catalog = get_catalog_endpoint("flex_session", files=SIM_FILES, answers=FLEX_ANSWERS)
        self.assertIn("/microform/v2/sessions", catalog)
        self.assertIn("Endpoint id: `microform_session`", catalog)

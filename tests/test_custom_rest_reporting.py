"""Custom AIM/ANET API payments stay on Payments REST. Reporting maps per method."""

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
from anet_vas_smb_mcp.tools.audience_reports import (  # noqa: E402
    OWNER_CHANGES,
    WORKSTREAM_CAPABILITIES,
)
from anet_vas_smb_mcp.tools.catalog_endpoint import get_catalog_endpoint  # noqa: E402
from anet_vas_smb_mcp.tools.move_tools import package_fit  # noqa: E402
from anet_vas_smb_mcp.tools.supervised_tools import SupervisedToolHandler  # noqa: E402
from anet_vas_smb_mcp.utils.catalog import (  # noqa: E402
    load_api_catalog,
    load_catalog_endpoints,
    load_move_catalog,
)
from anet_vas_smb_mcp.utils.destination import destination_conflict, destination_id  # noqa: E402

REPORTING_ONLY = json.dumps(
    [
        {
            "path": "reports/settlement.py",
            "excerpt": (
                "from authorizenet import apicontractsv1\n"
                "req = apicontractsv1.getSettledBatchListRequest()\n"
                "req2 = apicontractsv1.getTransactionListRequest()\n"
                "req3 = apicontractsv1.getTransactionDetailsRequest()\n"
                "req4 = apicontractsv1.getUnsettledTransactionListRequest()\n"
                "req5 = apicontractsv1.getTransactionListForCustomerRequest()\n"
                "req6 = apicontractsv1.getBatchStatisticsRequest()\n"
                "merchantAuthentication"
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
SOAP_CHARGE = json.dumps(
    [
        {
            "path": "AnetSoapClient.php",
            "excerpt": (
                "https://apitest.authorize.net/soap/v1/Service.asmx?WSDL "
                "CreateCustomerProfileTransaction profileTransAuthCapture customerProfileId"
            ),
        }
    ]
)
SOAP_CIM = json.dumps(
    [
        {
            "path": "cim.php",
            "excerpt": (
                "https://apitest.authorize.net/soap/v1/Service.asmx "
                "CreateCustomerProfileRequest customerProfileId merchantAuthentication"
            ),
        }
    ]
)
SOAP_ARB = json.dumps(
    [
        {
            "path": "arb.php",
            "excerpt": (
                "https://apitest.authorize.net/soap/v1/Service.asmx "
                "ARBCreateSubscriptionRequest merchantAuthentication"
            ),
        }
    ]
)
SOAP_REPORTING = json.dumps(
    [
        {
            "path": "reports.php",
            "excerpt": (
                "https://apitest.authorize.net/soap/v1/Service.asmx "
                "getSettledBatchListRequest getBatchStatisticsRequest merchantAuthentication"
            ),
        }
    ]
)


class CustomRestReportingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.inventory = InventoryToolHandler()
        cls.migration = MigrationToolHandler()
        cls.coverage = CoverageToolHandler()

    def test_aim_payments_stay_on_payments_rest(self) -> None:
        text = self.inventory.inventory_anet_integration(AIM_FILES)
        self.assertIn("Detected product: `AIM`", text)
        self.assertIn("Destination id: `rest_api`", text)
        self.assertIn("Direct custom API REST", text)
        self.assertEqual(destination_id("AIM"), "rest_api")
        mapped = self.migration.map_anet_concept("AIM")
        self.assertIn("/pts/v2/payments", mapped)

    def test_reporting_only_locks_reporting_rest_not_payments(self) -> None:
        text = self.inventory.inventory_anet_integration(REPORTING_ONLY)
        self.assertIn("Detected product: `Reporting`", text)
        self.assertIn("Destination id: `reporting`", text)
        self.assertIn("Payments REST is not the destination", text)
        self.assertNotIn("Destination id: `rest_api`", text)
        self.assertEqual(destination_id("Reporting"), "reporting")
        self.assertEqual(destination_conflict("Reporting"), [])
        refused = self.migration.get_code_template(
            "basic_payment",
            files=REPORTING_ONLY,
            language="python",
            jwt_form="shared_secret",
        )
        self.assertIn("Coding start refused", refused)
        self.assertIn("reporting REST", refused)

    def test_field_map_names_each_reporting_method(self) -> None:
        field_map = self.coverage.get_field_map("Reporting")
        self.assertIn("GET /tss/v2/transactions/{id}", field_map)
        self.assertIn("POST /tss/v2/searches", field_map)
        self.assertIn("GET /reporting/v3/payment-batch-summaries", field_map)
        self.assertIn("getTransactionListForCustomerRequest", field_map)
        self.assertIn("getBatchStatisticsRequest", field_map)
        self.assertIn("getSettledBatchListRequest", field_map)
        self.assertIn("Do not collapse every reporting call onto Transaction Search", field_map)
        flow = self.coverage.get_integration_flow("reporting")
        self.assertIn("GET /tss/v2/transactions/{id}", flow)
        self.assertIn("GET /reporting/v3/payment-batch-summaries", flow)

    def test_mapping_notes_move_credentials_to_jwt(self) -> None:
        mapped = self.migration.map_anet_concept("AIM")
        self.assertIn("JWT", mapped)
        self.assertNotIn("HTTP headers", mapped)
        notes = next(
            row["notes"]
            for row in load_api_catalog()["product_mappings"]
            if row["id"] == "aim_anet_api_to_custom_rest"
        )
        self.assertIn("JWT", notes)
        self.assertNotIn("HTTP headers", notes)

    def test_reporting_catalog_endpoints_exist(self) -> None:
        ids = {row["id"] for row in load_catalog_endpoints()["endpoints"]}
        for wanted in (
            "tss_search",
            "tss_transaction_get",
            "reporting_payment_batch_summaries",
            "reporting_reports",
            "reporting_report_downloads",
            "reporting_report_definitions",
        ):
            self.assertIn(wanted, ids)

    def test_leftover_reporting_calls_fail_the_check(self) -> None:
        leftover = self.inventory.check_replacement(
            files=REPORTING_ONLY,
            source_files=REPORTING_ONLY,
            answers=json.dumps({"jwt_form": "shared_secret", "language": "python"}),
        )
        self.assertIn("Authorize.Net reporting calls are still present", leftover)
        self.assertIn("Pass: `no`", leftover)

    def test_soap_charge_asks_and_does_not_invent_payments_rest(self) -> None:
        text = self.inventory.inventory_anet_integration(SOAP_CHARGE)
        self.assertIn("SOAP used as a charge API", text)
        self.assertNotIn("Destination id: `rest_api`", text)
        self.assertIn("Do not invent a destination", text)

    def test_package_fit_does_not_collapse_reporting_onto_search(self) -> None:
        package = load_move_catalog()["vas_smb_package"]
        search = next(row for row in package["capabilities"] if row["id"] == "search")
        self.assertNotIn("Authorize.Net reporting API calls", search["replaces"])
        self.assertEqual(package["product_fit"]["Reporting"], ["rest_api"])
        fit = package_fit("Reporting", [])
        names = fit[0]["capabilities"]
        self.assertEqual(names, ["REST API"])
        self.assertNotIn("Search (Transaction Search)", names)
        self.assertEqual(WORKSTREAM_CAPABILITIES["reporting"], ["rest_api"])
        self.assertIn("reporting REST", OWNER_CHANGES["reporting"])
        self.assertNotIn("transaction search in the new portal", OWNER_CHANGES["reporting"])

    def test_soap_cim_arb_and_reporting_keep_rest_destinations(self) -> None:
        cim = self.inventory.inventory_anet_integration(SOAP_CIM)
        self.assertIn("Destination id: `tms`", cim)
        arb = self.inventory.inventory_anet_integration(SOAP_ARB)
        self.assertIn("Destination id: `subscriptions`", arb)
        reporting = self.inventory.inventory_anet_integration(SOAP_REPORTING)
        self.assertIn("Detected product: `Reporting`", reporting)
        self.assertIn("Destination id: `reporting`", reporting)

    def test_aim_payments_path_returns_sale_not_token(self) -> None:
        sale = get_catalog_endpoint("POST /pts/v2/payments", files=AIM_FILES)
        self.assertIn("Endpoint id: `payment_sale`", sale)
        self.assertIn("/pts/v2/payments", sale)
        self.assertNotIn("Endpoint id: `payment_token`", sale)
        token = get_catalog_endpoint("payment_token", files=AIM_FILES)
        self.assertIn("Endpoint id: `payment_sale`", token)
        self.assertNotIn("Endpoint id: `payment_token`", token)

    def test_compile_commands_follow_custom_api_lock(self) -> None:
        aim = SupervisedToolHandler().get_compile_test_commands(
            language="javascript", product="AIM", files=AIM_FILES
        )
        self.assertIn("Payments REST", aim)
        self.assertNotIn("Unified Checkout: session created", aim)
        hosted = SupervisedToolHandler().get_compile_test_commands(
            language="javascript", product="SIM"
        )
        self.assertIn("Unified Checkout", hosted)


if __name__ == "__main__":
    unittest.main()

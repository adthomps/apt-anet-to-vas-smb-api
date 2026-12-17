"""Lightweight guidance MCP tests (stdlib unittest; no network, no secrets)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from anet_vas_smb_mcp.server import mcp  # noqa: E402
from anet_vas_smb_mcp.services.jwt_auth import jwt_code_change_suggestions  # noqa: E402
from anet_vas_smb_mcp.prompts.guidance import WORKFLOW_PROMPT  # noqa: E402
from anet_vas_smb_mcp.tools import (  # noqa: E402
    BlueprintToolHandler,
    CoverageToolHandler,
    InventoryToolHandler,
    MigrationToolHandler,
)
from anet_vas_smb_mcp.utils.catalog import (  # noqa: E402
    load_api_catalog,
    load_guidance_catalog,
)
from anet_vas_smb_mcp.utils.constants import ApiHosts  # noqa: E402
from anet_vas_smb_mcp.utils.mle import apply_guide_action  # noqa: E402

REQUIRED_TOOLS = (
    "get_field_map",
    "get_integration_flow",
    "get_api_sample",
    "troubleshoot_integration",
    "get_product_mapping_table",
    "map_anet_concept",
    "draft_integration_blueprint",
    "suggest_code_changes",
    "get_auth_guidance",
    "get_migration_checklist",
    "get_host_inventory",
    "get_response_code_guide",
    "get_guidance_identity",
    "inventory_anet_integration",
    "draft_migration_plan",
    "check_replacement",
    "get_catalog_endpoint",
)

LOCKED_DESTINATIONS = (
    ("SIM", "Unified Checkout"),
    ("DPM", "Flex"),
    ("AIM", "Direct custom API REST"),
    ("Invoicing", "Invoicing"),
    ("Simple Checkout", "Pay by Link"),
    ("Relay Response", "and/or Webhooks"),
    ("Silent Post", "Webhooks"),
)

DEPTH_FIELDS = (
    "when_to_pick",
    "anet_retired",
    "replacements",
    "auth_notes",
    "environments",
    "code_change_hints",
    "do_not_duplicate",
)

SECRETISH = ("begin private", "begin rsa", "-----begin", "sk_live")


class GuidanceMcpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        load_api_catalog.cache_clear()
        load_guidance_catalog.cache_clear()
        cls.catalog = load_api_catalog()
        cls.guidance = load_guidance_catalog()
        cls.migration = MigrationToolHandler()
        cls.coverage = CoverageToolHandler()
        cls.blueprint = BlueprintToolHandler()
        cls.inventory = InventoryToolHandler()

    def test_tool_registry(self) -> None:
        names = set(mcp._tool_manager._tools.keys())  # noqa: SLF001
        missing = [name for name in REQUIRED_TOOLS if name not in names]
        self.assertFalse(missing, f"missing tools: {missing}")

    def test_locked_product_mappings(self) -> None:
        table = self.migration.get_product_mapping_table()
        self.assertIn("SIM, DPM", table)
        self.assertIn("Unified Checkout or Flex", table)
        self.assertIn("Direct custom API REST", table)
        self.assertNotIn("Direct custom API REST or Payments REST", table)
        self.assertIn("Invoicing", table)
        self.assertIn("Pay by Link", table)
        self.assertIn("Unified Checkout or Flex and/or Webhooks", table)
        self.assertIn("Silent Post", table)
        for concept, expect in LOCKED_DESTINATIONS:
            out = self.migration.map_anet_concept(concept)
            self.assertIn(expect.lower(), out.lower(), concept)

    def test_mapping_depth_fields(self) -> None:
        catalog_fields = self.catalog.get("mapping_depth_fields") or []
        self.assertEqual(list(catalog_fields), list(DEPTH_FIELDS))
        rows = self.catalog.get("product_mappings") or []
        self.assertEqual(len(rows), 6)
        for row in rows:
            missing = [field for field in DEPTH_FIELDS if not row.get(field)]
            self.assertFalse(missing, f"{row.get('id')} missing {missing}")
        sim = self.migration.map_anet_concept("SIM").lower()
        for needle in (
            "when to pick which product",
            "what anet pieces go away",
            "what replaces them",
            "auth (jwt)",
            "apitest.visaacceptance.com",
            "api.visaacceptance.com",
            "@visaacceptance/mcp",
        ):
            self.assertIn(needle, sim)

    def test_field_map_tools(self) -> None:
        cases = (
            ("SIM", "x_tran_key"),
            ("AIM", "/pts/v2/payments"),
            ("Relay Response", "x_relay_url"),
            ("Silent Post", "v-c-signature"),
            ("Invoicing", "@visaacceptance/mcp"),
            ("Simple Checkout", "Pay by Link"),
            ("CIM", "customerProfileId"),
            ("ARB", "/rbs/v1"),
            ("AcceptUI", "Unified Checkout"),
            ("Reporting", "/tss/v2/searches"),
            ("ACH", "CHECK"),
            ("ACH", "/pts/v2/payments"),
            ("Apple Pay", "APPLEPAY"),
            ("Google Pay", "GOOGLEPAY"),
            ("PayPal", "PAYPAL"),
            ("3DS", "authentication-setups"),
            ("AVS", "billTo"),
            ("CVV", "securityCode"),
        )
        for concept, needle in cases:
            out = self.coverage.get_field_map(concept)
            self.assertIn(needle.lower(), out.lower(), concept)

    def test_auth_guidance(self) -> None:
        out = self.migration.get_auth_guidance("jwt").lower()
        for needle in (
            "jwt",
            "digest",
            "clock",
            "401",
            "request-method",
            "request-resource-path",
            "v-c-jwt-version",
            "p12",
            "shared secret",
            "rest client sdk",
            "encryptedrequest",
            "rsa-oaep-256",
        ):
            self.assertIn(needle, out)
        self.assertIn("http signature is out", out)
        refused = self.migration.get_auth_guidance("http_signature").lower()
        self.assertIn("http signature is out", refused)
        self.assertIn("jwt", refused)

    def test_integration_flows(self) -> None:
        sandbox = self.coverage.get_integration_flow("uc", "sandbox")
        self.assertIn("/uc/v1/sessions", sandbox)
        self.assertIn("apitest.visaacceptance.com", sandbox)
        flex = self.coverage.get_integration_flow("flex", "cas")
        self.assertIn("/microform/v2/sessions", flex)
        custom = self.coverage.get_integration_flow("aim", "production")
        self.assertIn("/pts/v2/payments", custom)
        self.assertIn("api.visaacceptance.com", custom)
        webhook = self.coverage.get_integration_flow("webhook", "sandbox")
        self.assertIn("v-c-signature", webhook)
        paylink = self.coverage.get_integration_flow("pay by link", "sandbox")
        self.assertIn("@visaacceptance/mcp", paylink)
        invoice = self.coverage.get_integration_flow("invoicing", "production")
        self.assertIn("@visaacceptance/mcp", invoice)
        reporting = self.coverage.get_integration_flow("reporting", "sandbox")
        self.assertIn("/tss/v2/searches", reporting)
        self.assertIn("Sandbox", reporting)
        self.assertNotIn("sandbox/CAS", reporting)
        echeck = self.coverage.get_integration_flow("echeck", "sandbox")
        self.assertIn("/pts/v2/payments", echeck)
        self.assertIn("paymentType.name", echeck)
        self.assertIn("check", echeck)
        self.assertIn("apitest.visaacceptance.com", echeck)
        self.assertNotIn("api.cybersource.com", echeck)

    def test_production_flows_omit_sandbox_host(self) -> None:
        for flow in ("aim", "uc", "flex", "webhook", "cim", "arb", "invoicing", "pay by link", "echeck"):
            for env in ("production", "live"):
                out = self.coverage.get_integration_flow(flow, env)
                self.assertNotIn(
                    "apitest.visaacceptance.com",
                    out,
                    f"{flow}/{env}",
                )
                self.assertIn("api.visaacceptance.com", out, f"{flow}/{env}")
        sandbox = self.coverage.get_integration_flow("aim", "sandbox")
        self.assertIn("apitest.visaacceptance.com", sandbox)
        self.assertNotIn("api.visaacceptance.com", sandbox)

    def test_default_hosted_blueprint_is_sim_uc(self) -> None:
        hosted = self.blueprint.draft_integration_blueprint(
            style="hosted",
            environment="sandbox",
            auth_mode="jwt",
            focus="payments",
        )
        self.assertIn("hosted_sim_dpm_to_uc_flex", hosted)
        self.assertNotIn("hosted_relay_to_uc_flex_webhooks", hosted)
        self.assertIn("Unified Checkout", hosted)
        dpm = self.blueprint.draft_integration_blueprint(
            style="hosted",
            environment="sandbox",
            auth_mode="jwt",
            focus="DPM",
        )
        self.assertIn("flex_token_payment", dpm)

    def test_cim_arb_maps_flows_and_blueprints(self) -> None:
        cim = self.migration.map_anet_concept("CIM")
        self.assertIn("companion mappings", cim.lower())
        self.assertIn("TMS /tms/v2", cim)
        tms_at = cim.find("TMS /tms/v2")
        soap_at = cim.find("SOAP API")
        self.assertTrue(tms_at != -1 and (soap_at == -1 or tms_at < soap_at))
        arb = self.migration.map_anet_concept("ARB")
        self.assertIn("companion mappings", arb.lower())
        self.assertIn("/rbs/", arb.lower())
        rbs_at = arb.find("/rbs/")
        soap_at = arb.find("SOAP API")
        self.assertTrue(rbs_at != -1 and (soap_at == -1 or rbs_at < soap_at))
        self.assertNotIn("Unknown", arb)
        cim_flow = self.coverage.get_integration_flow("cim", "sandbox")
        self.assertIn("/tms/v2/customers", cim_flow)
        arb_flow = self.coverage.get_integration_flow("arb", "production")
        self.assertIn("/rbs/v1/plans", arb_flow)
        tms_sample = self.coverage.get_api_sample("tms_customer", "sandbox")
        self.assertIn("/tms/v2/customers", tms_sample)
        rbs_sample = self.coverage.get_api_sample("rbs_subscription", "production")
        self.assertIn("/rbs/v1/subscriptions", rbs_sample)
        self.assertIn("api.visaacceptance.com", rbs_sample)
        self.assertNotIn("apitest.visaacceptance.com", rbs_sample)
        cim_bp = self.blueprint.draft_integration_blueprint(
            style="custom",
            environment="sandbox",
            auth_mode="jwt",
            focus="CIM",
        )
        self.assertIn("custom_cim_to_tms", cim_bp)
        self.assertIn("cim_to_tms", cim_bp)
        self.assertNotIn("custom_rest_payment_refund_void", cim_bp)
        arb_bp = self.blueprint.draft_integration_blueprint(
            style="custom",
            environment="cas",
            auth_mode="jwt",
            focus="ARB",
            blueprint_id="custom_arb_to_rbs",
        )
        self.assertIn("arb_to_rbs", arb_bp)
        self.assertNotIn("custom_rest_payment_refund_void", arb_bp)

    def test_false_maps_and_acceptui_alias(self) -> None:
        mle = self.migration.map_anet_concept("MLE")
        self.assertIn("no direct mapping", mle.lower())
        self.assertNotIn("## Locked product mappings", mle)
        self.assertNotIn("Silent Post → Webhooks", mle)
        bare_api = self.migration.map_anet_concept("API")
        self.assertIn("no direct mapping", bare_api.lower())
        self.assertNotIn("## Locked product mappings", bare_api)
        accept_ui = self.migration.map_anet_concept("AcceptUI")
        self.assertIn("Unified Checkout", accept_ui)
        self.assertIn("Flex", accept_ui)
        accept_spaced = self.migration.map_anet_concept("Accept UI")
        self.assertIn("Unified Checkout", accept_spaced)
        cim_name = self.migration.map_anet_concept("Customer Information Manager")
        self.assertIn("TMS", cim_name)

    def test_jwt_suggestions_use_current_claims(self) -> None:
        node = jwt_code_change_suggestions("node")
        python = jwt_code_change_suggestions("python")
        for blob in (node, python):
            self.assertIn("request-method", blob)
            self.assertIn("request-resource-path", blob)
            self.assertIn("v-c-jwt-version", blob)
            self.assertNotIn("v-c-date", blob)
        suggested = self.blueprint.suggest_code_changes(
            style="custom",
            auth_mode="jwt",
            focus="AIM",
            language="node",
        )
        self.assertIn("request-method", suggested)
        self.assertNotIn("v-c-date", suggested)
        sample = self.coverage.get_api_sample("jwt_headers", "sandbox")
        self.assertIn("request-method", sample)
        self.assertIn("v-c-jwt-version", sample)
        headers = next(row for row in self.guidance.get("samples") or [] if row.get("id") == "jwt_headers")
        self.assertNotIn("v-c-date", headers.get("request_headers") or {})
        self.assertNotIn("v-c-date", headers.get("jwt_claims") or {})

    def test_troubleshooting_tools(self) -> None:
        cases = (
            ("wrong_host", "apitest.visaacceptance.com"),
            ("auth_mismatch", "JWT"),
            ("http_401", "Clock skew"),
            ("webhook_signature", "v-c-signature"),
            ("capture_context_expiry", "15 minutes"),
            ("flex_uc_mixup", "Unified Checkout"),
        )
        for symptom, needle in cases:
            out = self.coverage.troubleshoot_integration(symptom, "sandbox", "jwt")
            self.assertIn(needle.lower(), out.lower(), symptom)

    def test_anet_and_vas_hosts_stay_on_their_systems(self) -> None:
        api_hosts = self.catalog.get("hosts") or {}
        anet = api_hosts.get("anet") or {}
        vas = api_hosts.get("vas") or {}
        guidance_hosts = self.guidance.get("hosts") or {}

        self.assertEqual(anet.get("production"), ApiHosts.ANET_PRODUCTION)
        self.assertEqual(anet.get("sandbox"), ApiHosts.ANET_SANDBOX)
        self.assertEqual(vas.get("cas"), ApiHosts.VAS_CAS)
        self.assertEqual(vas.get("sandbox"), ApiHosts.VAS_CAS)
        self.assertEqual(vas.get("production"), ApiHosts.VAS_PRODUCTION)
        self.assertEqual(guidance_hosts.get("anet_production"), ApiHosts.ANET_PRODUCTION)
        self.assertEqual(guidance_hosts.get("anet_sandbox"), ApiHosts.ANET_SANDBOX)
        self.assertEqual(guidance_hosts.get("vas_cas"), ApiHosts.VAS_CAS)
        self.assertEqual(guidance_hosts.get("vas_production"), ApiHosts.VAS_PRODUCTION)

        for label, host in (
            ("anet_production", str(anet.get("production") or "")),
            ("anet_sandbox", str(anet.get("sandbox") or "")),
            ("guidance_anet_production", str(guidance_hosts.get("anet_production") or "")),
            ("guidance_anet_sandbox", str(guidance_hosts.get("anet_sandbox") or "")),
        ):
            self.assertIn("authorize.net", host, label)
            self.assertNotIn("visaacceptance.com", host, label)
            self.assertNotIn("cybersource.com", host, label)
        for label, host in (
            ("vas_cas", str(vas.get("cas") or "")),
            ("vas_production", str(vas.get("production") or "")),
            ("guidance_vas_cas", str(guidance_hosts.get("vas_cas") or "")),
            ("guidance_vas_production", str(guidance_hosts.get("vas_production") or "")),
            ("guidance_sandbox", str(guidance_hosts.get("sandbox") or "")),
            ("guidance_production", str(guidance_hosts.get("production") or "")),
        ):
            self.assertIn("visaacceptance.com", host, label)
            self.assertNotIn("authorize.net", host, label)

        sandbox_env = next(
            row for row in (self.catalog.get("environments") or []) if row.get("id") == "sandbox"
        )
        self.assertNotIn("apitest", [str(a).lower() for a in (sandbox_env.get("aliases") or [])])

        overview = self.blueprint.get_environment_guide("overview")
        for host in (
            ApiHosts.ANET_PRODUCTION,
            ApiHosts.ANET_SANDBOX,
            ApiHosts.VAS_CAS,
            ApiHosts.VAS_PRODUCTION,
        ):
            self.assertIn(host, overview)

        apitest = self.blueprint.get_environment_guide("apitest")
        self.assertIn(ApiHosts.ANET_SANDBOX, apitest)
        self.assertIn(ApiHosts.VAS_CAS, apitest)

        anet_sandbox = self.blueprint.get_environment_guide("anet_sandbox")
        self.assertIn(ApiHosts.ANET_SANDBOX, anet_sandbox)
        self.assertNotIn("visaacceptance.com", anet_sandbox)
        self.assertNotIn("cybersource.com", anet_sandbox)
        anet_production = self.blueprint.get_environment_guide("anet_production")
        self.assertIn(ApiHosts.ANET_PRODUCTION, anet_production)
        self.assertNotIn("visaacceptance.com", anet_production)
        self.assertNotIn("cybersource.com", anet_production)

        vas_cas = self.blueprint.get_environment_guide("cas")
        self.assertIn(ApiHosts.VAS_CAS, vas_cas)
        self.assertNotIn("authorize.net", vas_cas)
        vas_prod = self.blueprint.get_environment_guide("production")
        self.assertIn(ApiHosts.VAS_PRODUCTION, vas_prod)
        self.assertNotIn("authorize.net", vas_prod)

        aim = self.migration.map_anet_concept("AIM")
        self.assertIn(ApiHosts.ANET_PRODUCTION, aim)
        self.assertIn(ApiHosts.ANET_SANDBOX, aim)
        self.assertIn(ApiHosts.VAS_CAS, aim)
        self.assertIn(ApiHosts.VAS_PRODUCTION, aim)
        table = self.migration.get_product_mapping_table()
        self.assertIn(ApiHosts.ANET_PRODUCTION, table)
        self.assertIn(ApiHosts.ANET_SANDBOX, table)
        self.assertIn(ApiHosts.VAS_CAS, table)
        self.assertIn(ApiHosts.VAS_PRODUCTION, table)

        flow = self.coverage.get_integration_flow("aim", "sandbox")
        self.assertIn(ApiHosts.VAS_CAS, flow)
        self.assertNotIn("authorize.net", flow)
        flow_prod = self.coverage.get_integration_flow("aim", "production")
        self.assertIn(ApiHosts.VAS_PRODUCTION, flow_prod)
        self.assertNotIn("authorize.net", flow_prod)

        sample = self.coverage.get_api_sample("payment_sale", "sandbox")
        self.assertIn(ApiHosts.VAS_CAS, sample)
        self.assertNotIn("authorize.net", sample)
        sample_prod = self.coverage.get_api_sample("payment_sale", "production")
        self.assertIn(ApiHosts.VAS_PRODUCTION, sample_prod)
        self.assertNotIn("authorize.net", sample_prod)

        unknown_alias = self.coverage.get_integration_flow("aim", "apitest")
        self.assertIn("Unknown", unknown_alias)

    def test_samples_use_placeholders_only(self) -> None:
        samples = self.guidance.get("samples") or []
        self.assertGreaterEqual(len(samples), 10)
        for row in samples:
            sample_id = str(row.get("id"))
            out = self.coverage.get_api_sample(sample_id, "sandbox")
            lowered = out.lower()
            self.assertIn("does not send this request", lowered, sample_id)
            self.assertTrue(
                "placeholder" in lowered or "<" in out or "guidance only" in lowered,
                sample_id,
            )
            for token in SECRETISH:
                self.assertNotIn(token, lowered, sample_id)
            self.assertIn("apitest.visaacceptance.com", out, sample_id)

    def test_host_inventory_and_response_codes(self) -> None:
        inventory = self.migration.get_host_inventory()
        for needle in (
            "Production",
            "Sandbox",
            "https://apitest.visaacceptance.com",
            "https://api.visaacceptance.com",
            "https://cte.acceptance.visa.com/",
            "https://acceptance.visa.com/",
            "https://jstest.authorize.net/v1/Accept.js",
            "https://js.authorize.net/v3/AcceptUI.js",
            "https://test.authorize.net/gateway/transact.dll",
            "POST https://apitest.authorize.net/rest/v1/webhooks",
            "POST https://api.authorize.net/rest/v1/webhooks",
            "live host api.authorize.net plus the printed Sandbox path",
        ):
            self.assertIn(needle, inventory)
        self.assertNotIn("developer.plus.authorize.net", inventory)
        codes = self.migration.get_response_code_guide()
        self.assertIn("DECLINED", codes)
        self.assertIn("https://developer.visaacceptance.com/api/reference/response-codes.html", codes)
        self.assertIn("responseCode 4 stays unpaired", codes)
        self.assertIn("AUTHORIZED_PENDING_REVIEW", codes)
        self.assertIn("payments.authorization.status.reviewed", codes)
        self.assertIn("Payment Center status Held for Review", codes)
        echeck_sample = self.coverage.get_api_sample("echeck_debit", "sandbox")
        self.assertIn("/pts/v2/payments", echeck_sample)
        self.assertIn('"name": "check"', echeck_sample)
        self.assertIn("apitest.visaacceptance.com", echeck_sample)
        self.assertNotIn("cybersource.com", echeck_sample)
        declined = self.migration.get_response_code_guide(status="DECLINED")
        self.assertIn("DECLINED", declined)
        docs = self.catalog.get("docs") or {}
        self.assertEqual(docs.get("authorize_net"), "https://developer.authorize.net")
        self.assertEqual(docs.get("vas"), "https://docs.visaacceptance.com/vas/experience/")
        self.assertEqual(docs.get("vas_smb"), "https://docs.visaacceptance.com/smb/experience/")
        self.assertEqual([mode.get("id") for mode in self.catalog.get("auth_modes") or []], ["jwt"])
        uc = self.coverage.get_api_sample("uc_session", "sandbox")
        for needle in (
            "allowedPaymentTypes",
            "clientVersion",
            "https://merchant.example",
        ):
            self.assertIn(needle, uc)
        request = self.guidance
        uc_sample = next(row for row in request.get("samples") or [] if row.get("id") == "uc_session")
        origins = (uc_sample.get("request") or {}).get("targetOrigins") or []
        self.assertTrue(origins and all(str(item).startswith("https://") for item in origins))
        self.assertIn("allowedPaymentTypes", uc_sample.get("request") or {})
        self.assertIn("clientVersion", uc_sample.get("request") or {})
        cim = self.coverage.get_field_map("CIM")
        self.assertIn("/tms/v2/customers/{customerTokenId}/payment-instruments", cim)
        self.assertIn("manual", cim.lower())

    def test_inventory_sim_dpm_aim_and_secrets(self) -> None:
        import json

        sim_files = json.dumps(
            [
                {
                    "path": "public/index.html",
                    "excerpt": "Amount: 1.00 USD. Gateway https://test.authorize.net/gateway/transact.dll",
                },
                {
                    "path": "src/index.js",
                    "excerpt": (
                        "x_login, x_method: \"CC\", x_type: \"AUTH_CAPTURE\", x_amount: \"1.00\", "
                        "x_fp_sequence, x_fp_timestamp, x_fp_hash, x_relay_response: \"FALSE\", "
                        "fingerprint. ANET_SIGNATURE_KEY=super-secret-value"
                    ),
                },
            ]
        )
        sim = self.inventory.inventory_anet_integration(sim_files)
        self.assertIn("Detected product: `SIM`", sim)
        self.assertIn("1.00", sim)
        self.assertIn("page text", sim)
        self.assertIn("AUTH_CAPTURE", sim)
        self.assertNotIn("super-secret-value", sim)
        self.assertIn("redacted", sim.lower())
        refused = self.inventory.inventory_anet_integration(
            json.dumps([{"path": ".dev.vars", "excerpt": "ANET_SIGNATURE_KEY=nope"}])
        )
        self.assertIn("refused", refused.lower())
        self.assertNotIn("nope", refused)
        dpm = self.inventory.inventory_anet_integration(
            json.dumps(
                [
                    {
                        "path": "form.html",
                        "excerpt": "x_card_num x_exp_date hosted form post",
                    }
                ]
            )
        )
        self.assertIn("Detected product: `DPM`", dpm)
        aim = self.inventory.inventory_anet_integration(
            json.dumps(
                [
                    {
                        "path": "charge.xml",
                        "excerpt": "<createTransactionRequest><transactionType>authCaptureTransaction</transactionType></createTransactionRequest>",
                    }
                ]
            )
        )
        self.assertIn("Detected product: `AIM`", aim)
        plan = self.inventory.draft_migration_plan(files=sim_files)
        self.assertIn("Replacement ready: `no`", plan)
        self.assertIn("`jwt_form`", plan)
        self.assertIn("`country`", plan)
        self.assertNotIn("HTTP Signature headers", plan)
        self.assertNotIn("v-c-date", plan)
        answered = self.inventory.draft_migration_plan(
            files=sim_files,
            jwt_form="shared_secret",
            destination="Unified Checkout",
            answers=json.dumps(
                {
                    "country": "US",
                    "locale": "en_US",
                    "origin": "https://checkout.example",
                    "client_version": "1.0",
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
                }
            ),
        )
        self.assertIn("Replacement ready: `yes`", answered)
        self.assertIn("shared secret key pair", answered)
        self.assertIn("1.00", answered)
        self.assertIn("POST /uc/v1/sessions", answered)
        self.assertIn("uc_session", answered)

    def test_sim_map_suggestions_templates_and_refusals(self) -> None:
        field_map = self.coverage.get_field_map("SIM")
        for needle in (
            "x_fp_sequence",
            "x_fp_timestamp",
            "AUTH_CAPTURE",
            "x_relay_response",
            "x_description",
            "x_cancel_url",
            "JWT claim",
        ):
            self.assertIn(needle, field_map)
        sim = self.blueprint.suggest_code_changes(
            style="hosted", auth_mode="shared_secret", focus="SIM", language="node"
        )
        self.assertIn("Unified Checkout", sim)
        self.assertIn("POST /uc/v1/sessions", sim)
        self.assertIn("shared secret key pair", sim)
        self.assertNotIn("Pay by Link", sim)
        self.assertNotIn("Invoicing", sim)
        simple = self.blueprint.suggest_code_changes(
            style="hosted", auth_mode="jwt", focus="Simple Checkout"
        )
        self.assertIn("Pay by Link", simple)
        blueprint = self.blueprint.draft_integration_blueprint(
            style="hosted",
            environment="sandbox",
            auth_mode="shared_secret",
            focus="SIM",
        )
        self.assertIn("shared_secret", blueprint)
        self.assertIn("shared secret key pair", blueprint)
        for tool_out in (
            self.blueprint.draft_integration_blueprint(auth_mode="http_signature"),
            self.blueprint.suggest_code_changes(auth_mode="http_signature"),
            self.migration.get_code_template("http_signature"),
            self.inventory.draft_migration_plan(jwt_form="http_signature"),
            self.migration.get_auth_guidance("http_signature"),
        ):
            self.assertIn("HTTP Signature is out", tool_out)
            self.assertNotIn("Blueprint:", tool_out)
        template = self.migration.get_code_template("uc_session", "node")
        self.assertIn("allowedPaymentTypes", template)
        self.assertIn("clientVersion", template)
        self.assertIn("https", template)
        self.assertNotIn("v-c-date", template)
        self.assertNotIn("HTTP Signature is out", template.replace("HTTP Signature. This guide uses JWT.", ""))
        self.assertIn("encryptedRequest", template)
        identity = self.inventory.get_guidance_identity()
        self.assertIn("JWT only", identity)
        self.assertIn("shared_secret", identity)
        auth_line = next(line for line in identity.splitlines() if line.startswith("- Auth paragraph:"))
        self.assertNotIn("September 2026", auth_line)
        self.assertIn("HTTP Signature is out", auth_line)
        self.assertTrue(WORKFLOW_PROMPT.strip().startswith("You are integrating"))
        self.assertIn("inventory_anet_integration", WORKFLOW_PROMPT)
        self.assertIn("Ask the open questions", WORKFLOW_PROMPT)
        overview = self.migration.get_integration_overview()
        self.assertNotIn("September 2026", overview)
        self.assertIn("JWT only", overview)

    def test_per_endpoint_mle_applicability(self) -> None:
        uc = self.coverage.get_catalog_endpoint("POST /uc/v1/sessions")
        self.assertIn("Official request MLE: `Optional`", uc)
        self.assertIn("Official response MLE: `Optional`", uc)
        self.assertIn("This guide's request action: `required by this guide`", uc)
        self.assertIn("This guide's response action: `required by this guide`", uc)
        self.assertIn("encryptedRequest", uc)
        self.assertIn("encryptedResponse", uc)
        self.assertIn("RSA-OAEP-256", uc)
        self.assertIn("https://developer.visaacceptance.com/products/authentication.html", uc)
        self.assertIn("restgs-mle-intro.md", uc)
        self.assertNotIn("-----BEGIN", uc)
        self.assertNotIn("openssl", uc.lower())
        self.assertNotIn("encryptToJwe", uc)
        self.assertNotIn("mandatory-mle-off", uc.lower())
        sample = self.coverage.get_catalog_endpoint("uc_session")
        self.assertIn("POST /uc/v1/sessions", sample)
        payment = self.coverage.get_catalog_endpoint("POST /pts/v2/payments")
        self.assertIn("Official request MLE: `Optional`", payment)
        self.assertIn("required by this guide", payment)
        flex = self.coverage.get_catalog_endpoint("GET /flex/v2/payment-details/{jti}")
        self.assertIn("Official request MLE: `N/A`", flex)
        self.assertIn("This guide's request action: `N/A`", flex)
        self.assertIn("Official response MLE: `Optional`", flex)
        self.assertIn("This guide's response action: `required by this guide`", flex)
        get_invoice = self.coverage.get_catalog_endpoint("GET /invoicing/v2/invoices/{id}")
        self.assertIn("This guide's request action: `N/A`", get_invoice)
        webhook = self.coverage.get_catalog_endpoint(
            "POST /notification-subscriptions/v2/webhooks"
        )
        self.assertIn("Official request MLE: `unconfirmed`", webhook)
        self.assertIn("Official response MLE: `unconfirmed`", webhook)
        self.assertIn("Wait", webhook)
        self.assertIn("separate subscription certificate", webhook)
        self.assertIn("digital signature key", webhook)
        boarding_get = self.coverage.get_catalog_endpoint(
            "GET /boarding/v1/registrations/{registrationId}"
        )
        self.assertIn("Official response MLE: `Mandatory`", boarding_get)
        self.assertIn("This guide's response action: `mandatory`", boarding_get)
        unknown = self.coverage.get_catalog_endpoint("POST /invented/v1/nope")
        self.assertIn("does not invent a path", unknown.lower())
        self.assertIn("Unknown catalog endpoint", unknown)
        self.assertIn("POST /uc/v1/sessions", unknown)
        detailed = self.migration.list_vas_smb_apis(detailed=True)
        self.assertIn("endpoint_mle", detailed)
        self.assertIn("required by this guide", detailed)
        self.assertIn("/uc/v1/sessions", detailed)
        request_action, _ = apply_guide_action("POST", "Not Enabled", "request")
        response_action, _ = apply_guide_action("POST", "Not Enabled", "response")
        self.assertEqual(request_action, "Not Enabled")
        self.assertEqual(response_action, "Not Enabled")
        get_request, _ = apply_guide_action("GET", "Optional", "request")
        delete_request, _ = apply_guide_action("DELETE", "Optional", "request")
        self.assertEqual(get_request, "N/A")
        self.assertEqual(delete_request, "N/A")
        uc_replacement = self.inventory.check_replacement(
            files='[{"path":"uc.js","excerpt":"POST /uc/v1/sessions allowedPaymentTypes clientVersion https://shop.example encryptedRequest encryptedResponse RSA-OAEP-256 AUTH_CAPTURE"}]',
            answers='{"destination":"Unified Checkout"}',
        )
        self.assertNotIn("MLE shapes missing on the session POST.", uc_replacement)
        unused = self.inventory.check_replacement(
            files='[{"path":"pay.js","excerpt":"POST /pts/v2/payments AUTH_CAPTURE encryptedRequest encryptedResponse RSA-OAEP-256 Optional MLE can go through with or without MLE"}]',
            answers='{"destination":"Direct custom API REST"}',
        )
        self.assertIn("treats Optional MLE as unused", unused)
        aim_no_session = self.inventory.check_replacement(
            files='[{"path":"pay.js","excerpt":"POST /pts/v2/payments AUTH_CAPTURE encryptedRequest encryptedResponse RSA-OAEP-256"}]',
            answers='{"destination":"Direct custom API REST"}',
        )
        self.assertNotIn("MLE shapes missing on the session POST.", aim_no_session)


if __name__ == "__main__":
    unittest.main()

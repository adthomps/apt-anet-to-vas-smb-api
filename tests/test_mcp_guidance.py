"""Lightweight guidance MCP tests (stdlib unittest; no network, no secrets)."""

from __future__ import annotations

import asyncio
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from tests.start_answers import AIM_START, LINK_START, SIM_START  # noqa: E402

from anet_vas_smb_mcp.prompts.guidance import WORKFLOW_PROMPT  # noqa: E402
from anet_vas_smb_mcp.server import mcp  # noqa: E402
from anet_vas_smb_mcp.services.jwt_auth import jwt_code_change_suggestions  # noqa: E402
from anet_vas_smb_mcp.tools import (  # noqa: E402
    BlueprintToolHandler,
    CoverageToolHandler,
    InventoryToolHandler,
    MigrationToolHandler,
    SupervisedToolHandler,
)
from anet_vas_smb_mcp.utils.catalog import (  # noqa: E402
    load_api_catalog,
    load_catalog_endpoints,
    load_guidance_catalog,
)
from anet_vas_smb_mcp.utils.constants import ApiHosts  # noqa: E402
from anet_vas_smb_mcp.utils.skill_files import (  # noqa: E402
    REFERENCE_FILES,
    SKILL_RESOURCE_URIS,
    read_skill_text,
    skill_dir,
)

REQUIRED_TOOLS = (
    "get_field_map",
    "get_integration_flow",
    "get_catalog_endpoint",
    "get_api_sample",
    "troubleshoot_integration",
    "get_product_mapping_table",
    "map_anet_concept",
    "draft_integration_blueprint",
    "suggest_code_changes",
    "get_auth_guidance",
    "get_move_checklist",
    "get_environment_guide",
    "get_response_code_guide",
    "get_guidance_identity",
    "inventory_anet_integration",
    "gather_anet_excerpts",
    "draft_move_plan",
    "propose_file_writes",
    "apply_file_writes",
    "check_replacement",
    "get_compile_test_commands",
)

LOCKED_DESTINATIONS = (
    ("SIM", "Unified Checkout"),
    ("DPM", "Unified Checkout"),
    ("AIM", "Direct custom API REST"),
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
        load_catalog_endpoints.cache_clear()
        cls.catalog = load_api_catalog()
        cls.guidance = load_guidance_catalog()
        cls.endpoints = load_catalog_endpoints()
        cls.migration = MigrationToolHandler()
        cls.coverage = CoverageToolHandler()
        cls.blueprint = BlueprintToolHandler()
        cls.inventory = InventoryToolHandler()
        cls.supervised = SupervisedToolHandler(cls.inventory)

    def test_tool_registry(self) -> None:
        names = set(mcp._tool_manager._tools.keys())  # noqa: SLF001
        missing = [name for name in REQUIRED_TOOLS if name not in names]
        self.assertFalse(missing, f"missing tools: {missing}")

    def test_locked_product_mappings(self) -> None:
        table = self.migration.get_product_mapping_table()
        self.assertIn("SIM, DPM", table)
        self.assertIn("Unified Checkout", table)
        self.assertNotIn("| Unified Checkout or Flex |", table)
        self.assertIn("| Unified Checkout |", table)
        self.assertIn("Direct custom API REST", table)
        self.assertNotIn("Direct custom API REST or Payments REST", table)
        self.assertNotIn("Invoicing", table)
        self.assertIn("Pay by Link", table)
        self.assertIn("Unified Checkout and/or Webhooks", table)
        self.assertIn("Silent Post", table)
        for concept, expect in LOCKED_DESTINATIONS:
            out = self.migration.map_anet_concept(concept)
            self.assertIn(expect.lower(), out.lower(), concept)

    def test_mapping_depth_fields(self) -> None:
        catalog_fields = self.catalog.get("mapping_depth_fields") or []
        self.assertEqual(list(catalog_fields), list(DEPTH_FIELDS))
        rows = self.catalog.get("product_mappings") or []
        self.assertEqual(len(rows), 7)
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
            ("Simple Checkout", "Pay by Link"),
            ("CIM", "customerProfileId"),
            ("ARB", "/rbs/v1"),
            ("AcceptUI", "Unified Checkout"),
            ("Reporting", "/reporting/v3/payment-batch-summaries"),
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
            "which jwt form",
            "https://cte.acceptance.visa.com/",
            "https://acceptance.visa.com/",
        ):
            self.assertIn(needle, out)
        self.assertIn("jwt only", out)
        self.assertNotIn("requested form: p12", out)
        self.assertNotIn("requested form: shared secret", out)
        self.assertNotIn("requested form: rest client sdk", out)
        self.assertNotIn("pip install", out)
        self.assertNotIn("npm install", out)
        refused = self.migration.get_auth_guidance("http_signature").lower()
        self.assertIn("jwt only", refused)
        self.assertIn("jwt", refused)

    def test_jwt_setup_forms_and_rest_sdk_gate(self) -> None:
        forbidden = (
            "businesscenter",
            "businesscenter.visaacceptance.com",
            "4111111111111111",
            "-----begin",
            "openssl",
            "hmac",
            "base64(sha-256",
            "http_signature",
        )
        p12 = self.migration.get_auth_guidance("p12")
        shared = self.migration.get_auth_guidance("shared_secret")
        sdk_no_lang = self.migration.get_auth_guidance("rest_sdk")
        sdk = self.migration.get_auth_guidance(
            "rest_sdk",
            language="python",
            environment="sandbox",
            sdk_signing_key="",
        )
        for blob in (p12, shared, sdk_no_lang, sdk):
            lowered = blob.lower()
            for needle in forbidden:
                self.assertNotIn(needle, lowered, needle)
            self.assertIn("https://cte.acceptance.visa.com/", blob)
            self.assertIn("https://acceptance.visa.com/", blob)
            self.assertIn("https://apitest.visaacceptance.com", blob)
            self.assertIn("https://api.visaacceptance.com", blob)
            self.assertIn("JWT only", blob)
        self.assertIn("Requested form: P12 certificate", p12)
        self.assertIn("VAS_SMB_P12_PATH", p12)
        self.assertIn("VAS_SMB_P12_PASSWORD", p12)
        self.assertNotIn("pip install", p12.lower())
        self.assertIn("Requested form: shared secret key pair", shared)
        self.assertIn("VAS_SMB_SECRET_KEY", shared)
        self.assertIn("signs the JWT", shared)
        self.assertNotIn("pip install", shared.lower())
        self.assertIn("language is unanswered", sdk_no_lang.lower())
        self.assertIn("do not default to python", sdk_no_lang.lower())
        self.assertNotIn("pip install", sdk_no_lang.lower())
        self.assertNotIn("v0.0.73", sdk_no_lang)
        for needle in (
            "official REST Client SDK",
            "constructs the JWT",
            "P12 certificate",
            "shared secret key pair",
            "https://apitest.visaacceptance.com",
            "https://api.visaacceptance.com",
            "encryptedRequest",
            "encryptedResponse",
            "RSA-OAEP-256",
            "pip install cybersource-rest-client-python",
            "v0.0.73",
            "run_environment",
            "merchantid",
            "Which signing key",
            "ban a new package",
            "TLS-inspecting proxy",
        ):
            self.assertIn(needle, sdk)
        self.assertNotIn("createAuthHeaders", sdk)
        self.assertNotIn("build_jwt_headers", sdk)
        jwt_auth_ask = self.migration.get_code_template("jwt_auth")
        self.assertIn("Which JWT form", jwt_auth_ask)
        sdk_answers = dict(AIM_START)
        sdk_answers.update(
            {
                "jwt_form": "rest_sdk",
                "sdk_signing_key": "shared secret key pair",
                "sdk_new_package": "no",
                "sdk_tls_proxy": "no",
            }
        )
        sdk_template = self.migration.get_code_template(
            "jwt_auth", "python", jwt_form="rest_sdk", answers=json.dumps(sdk_answers)
        )
        self.assertIn("REST Client SDK", sdk_template)
        self.assertNotIn("createAuthHeaders", sdk_template)
        plan = self.inventory.draft_migration_plan(jwt_form="rest_sdk")
        self.assertIn("REST Client SDK", plan)
        self.assertIn("get_auth_guidance", plan)
        self.assertIn("mode=`rest_sdk`", plan)
        self.assertIn("`sdk_signing_key`", plan)
        aim = self.inventory.inventory_anet_integration(
            '[{"path":"charge.xml","excerpt":"<createTransactionRequest><transactionType>authCaptureTransaction</transactionType></createTransactionRequest>"}]'
        )
        self.assertIn("`jwt_form`", aim)
        self.assertIn("code did not show the form", aim.lower())

    def test_integration_flows(self) -> None:
        sandbox = self.coverage.get_integration_flow("uc", "sandbox")
        self.assertIn("/uc/v1/sessions", sandbox)
        self.assertIn("apitest.visaacceptance.com", sandbox)
        flex_refused = self.coverage.get_integration_flow("flex", "cas")
        self.assertIn("Flow refused", flex_refused)
        self.assertNotIn("/microform/v2/sessions", flex_refused)
        flex = self.coverage.get_integration_flow(
            "flex",
            "cas",
            files=json.dumps(
                [
                    {
                        "path": "public/index.html",
                        "excerpt": (
                            "SIM fingerprint x_fp_hash x_fp_sequence x_fp_timestamp x_login "
                            "https://test.authorize.net/gateway/transact.dll x_amount 19.99"
                        ),
                    }
                ]
            ),
            answers=json.dumps({"uc_cannot": "yes"}),
        )
        self.assertIn("/microform/v2/sessions", flex)
        custom = self.coverage.get_integration_flow("aim", "production")
        self.assertIn("/pts/v2/payments", custom)
        self.assertIn("api.visaacceptance.com", custom)
        webhook = self.coverage.get_integration_flow("webhook", "sandbox")
        self.assertIn("v-c-signature", webhook)
        paylink = self.coverage.get_integration_flow("pay by link", "sandbox")
        self.assertIn("@visaacceptance/mcp", paylink)
        reporting = self.coverage.get_integration_flow("reporting", "sandbox")
        self.assertIn("/tss/v2/searches", reporting)
        self.assertIn("/reporting/v3/payment-batch-summaries", reporting)
        self.assertIn("Sandbox", reporting)
        self.assertNotIn("sandbox/CAS", reporting)
        echeck = self.coverage.get_integration_flow("echeck", "sandbox")
        self.assertIn("/pts/v2/payments", echeck)
        self.assertIn("paymentType.name", echeck)
        self.assertIn("check", echeck)
        self.assertIn("apitest.visaacceptance.com", echeck)
        self.assertNotIn("api.cybersource.com", echeck)

    def test_production_flows_omit_sandbox_host(self) -> None:
        flex_files = json.dumps(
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
        flex_answers = json.dumps({"uc_cannot": "yes"})
        for flow in ("aim", "uc", "flex", "webhook", "cim", "arb", "pay by link", "echeck"):
            for env in ("production", "live"):
                kwargs = {}
                if flow == "flex":
                    kwargs = {"files": flex_files, "answers": flex_answers}
                out = self.coverage.get_integration_flow(flow, env, **kwargs)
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
            focus="SIM",
        )
        refused = self.blueprint.draft_integration_blueprint(
            style="custom",
            environment="sandbox",
            auth_mode="jwt",
            focus="payments",
        )
        self.assertIn("Blueprint refused", refused)
        self.assertIn("Inventory first", refused)
        self.assertNotIn("custom_aim_anet_api_to_rest", refused)
        self.assertIn("hosted_sim_dpm_to_uc_flex", hosted)
        self.assertNotIn("hosted_relay_to_uc_flex_webhooks", hosted)
        self.assertIn("Unified Checkout", hosted)
        dpm = self.blueprint.draft_integration_blueprint(
            style="hosted",
            environment="sandbox",
            auth_mode="jwt",
            focus="DPM",
        )
        self.assertIn("uc_capture_complete", dpm)
        self.assertNotIn("flex_token_payment", dpm)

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
        node = jwt_code_change_suggestions("node", "shared_secret")
        python = jwt_code_change_suggestions("python", "p12")
        unanswered = jwt_code_change_suggestions("node")
        sdk = jwt_code_change_suggestions("node", "rest_sdk")
        for blob in (node, python):
            self.assertIn("request-method", blob)
            self.assertIn("request-resource-path", blob)
            self.assertIn("v-c-jwt-version", blob)
            self.assertNotIn("v-c-date", blob)
        self.assertIn("Which JWT form", unanswered)
        self.assertNotIn("createAuthHeaders", unanswered)
        self.assertIn("official REST Client SDK", sdk)
        self.assertNotIn("createAuthHeaders", sdk)
        suggested = self.blueprint.suggest_code_changes(
            style="custom",
            auth_mode="shared_secret",
            focus="AIM",
            language="node",
            answers=json.dumps({**AIM_START, "language": "node"}),
        )
        self.assertIn("request-method", suggested)
        self.assertNotIn("v-c-date", suggested)
        sdk_suggest = self.blueprint.suggest_code_changes(
            style="custom",
            auth_mode="rest_sdk",
            focus="AIM",
            language="python",
            answers=json.dumps(
                {
                    **AIM_START,
                    "jwt_form": "rest_sdk",
                    "sdk_signing_key": "shared secret key pair",
                    "sdk_new_package": "no",
                    "sdk_tls_proxy": "no",
                }
            ),
        )
        self.assertIn("REST Client SDK", sdk_suggest)
        self.assertIn("https://developer.visaacceptance.com/resources/rest-api-sdks.html", sdk_suggest)
        self.assertIn("does not download SDKs", sdk_suggest)
        self.assertNotIn("createAuthHeaders", sdk_suggest)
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
        self.assertIn("https://developer.visaacceptance.com/hello-world/testing-guide.html", codes)
        self.assertIn(
            "https://docs.visaacceptance.com/experience/merchant/payments/payments-enterprise/get-started-payments/",
            codes,
        )
        self.assertIn(
            "https://docs.visaacceptance.com/experience/merchant/checkout/unified-checkout/testing/test-cards/test-cards/",
            codes,
        )
        self.assertIn("responseCode 4 stays unpaired", codes)
        self.assertIn("AUTHORIZED_PENDING_REVIEW", codes)
        self.assertIn("payments.authorization.status.reviewed", codes)
        self.assertIn("Payment Center status Held for Review", codes)
        self.assertIn("does not send a payment", codes)
        self.assertIn("does not copy those card tables", codes)
        self.assertIn("written replacement", codes)
        self.assertNotIn("developer.plus.authorize.net", codes)
        for card in (
            "4111111111111111",
            "4111 1111 1111 1111",
            "5555555555554444",
            "378282246310005",
            "6011111111111117",
            "4622943127013705",
            "42423482938483873",
            "4111111111111112",
        ):
            self.assertNotIn(card, codes)
        docs = self.catalog.get("docs") or {}
        self.assertEqual(
            docs.get("response_codes"),
            "https://developer.visaacceptance.com/api/reference/response-codes.html",
        )
        self.assertEqual(
            docs.get("sandbox_testing_guide"),
            "https://developer.visaacceptance.com/hello-world/testing-guide.html",
        )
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
            "omit",
            "<HTTPS_ORIGIN_OR_URL_FROM_ANSWER>",
            "https",
            "placeholders are not merchant facts",
        ):
            self.assertIn(needle, uc.lower() if needle == "placeholders are not merchant facts" else uc)
        request = self.guidance
        uc_sample = next(row for row in request.get("samples") or [] if row.get("id") == "uc_session")
        origins = (uc_sample.get("request") or {}).get("targetOrigins") or []
        self.assertEqual(origins, ["<HTTPS_ORIGIN_OR_URL_FROM_ANSWER>"])
        self.assertIn("must contain https", (uc_sample.get("response_notes") or "").lower())
        self.assertIn("allowedPaymentTypes", uc_sample.get("request") or {})
        self.assertNotIn("clientVersion", uc_sample.get("request") or {})
        self.assertIn("omit", (uc_sample.get("response_notes") or "").lower())
        cim = self.coverage.get_field_map("CIM")
        self.assertIn("/tms/v2/customers/{customerTokenId}/payment-instruments", cim)
        self.assertIn("official pci-compliant data transfer", cim.lower())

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
        self.assertIn("Destination id: `unified_checkout`", dpm)
        self.assertNotIn("`destination`", dpm)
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
        self.assertIn("Detected product: `ANET API`", aim)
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
                    "checkout_layout": "embedded",
                    "add_payment_types": "no",
                    "save_credentials": "no",
                    "payer_auth": "no",
                    "fulfillment_needs_webhook": "wait",
                    "send_receipt_email": "no",
                    "language": "javascript",
                    "partner_integration": "no",
                    "secret_store": "process environment variables",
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
            style="hosted",
            auth_mode="shared_secret",
            focus="SIM",
            language="node",
            answers=json.dumps({**SIM_START, "language": "node"}),
        )
        self.assertIn("Unified Checkout", sim)
        self.assertIn("POST /uc/v1/sessions", sim)
        self.assertIn("shared secret key pair", sim)
        self.assertNotIn("Pay by Link", sim)
        self.assertNotIn("Invoicing", sim)
        simple = self.blueprint.suggest_code_changes(
            style="hosted",
            auth_mode="shared_secret",
            focus="Simple Checkout",
            language="javascript",
            answers=json.dumps({**LINK_START, "language": "javascript"}),
        )
        self.assertIn("Pay by Link", simple)
        jwt_form_ask = self.blueprint.suggest_code_changes(
            style="custom", auth_mode="jwt", focus="AIM", language="python"
        )
        self.assertIn("Which JWT form", jwt_form_ask)
        self.assertNotIn("```python", jwt_form_ask)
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
            self.assertIn("JWT only", tool_out)
            self.assertNotIn("Blueprint:", tool_out)
        template = self.migration.get_code_template(
            "uc_session",
            "node",
            jwt_form="shared_secret",
            answers=json.dumps({**SIM_START, "language": "node"}),
        )
        self.assertIn("allowedPaymentTypes", template)
        self.assertIn("clientVersion", template)
        self.assertIn("https", template)
        self.assertNotIn("v-c-date", template)
        self.assertIn("JWT", template)
        self.assertIn("encryptedRequest", template)
        identity = self.inventory.get_guidance_identity()
        self.assertIn("JWT only", identity)
        self.assertIn("shared_secret", identity)
        self.assertIn("check_replacement", identity)
        self.assertIn("makes no authenticated VAS call", identity)
        self.assertNotIn("`verify_sandbox_credentials`", identity)
        self.assertIn("scripts/verify_sandbox_credentials.py", identity)
        auth_line = next(line for line in identity.splitlines() if line.startswith("- Auth paragraph:"))
        self.assertNotIn("September 2026", auth_line)
        self.assertIn("JWT only", auth_line)
        self.assertIn("Source stamp", identity)
        self.assertIn("https://developer.authorize.net", identity)
        self.assertIn("https://docs.visaacceptance.com/vas/experience/", identity)
        self.assertIn("https://docs.visaacceptance.com/smb/experience/", identity)
        self.assertNotIn("developer.plus.authorize.net", identity)

    def test_catalog_identity_cleanup(self) -> None:
        compact = self.migration.list_vas_smb_apis(False)
        detailed = self.migration.list_vas_smb_apis(True)
        for out in (compact, detailed):
            lowered = out.lower()
            self.assertNotIn("boarding", lowered)
            self.assertNotIn("/boarding/v1", lowered)
        self.assertFalse(
            any(str(row.get("id") or "").lower() == "boarding" for row in self.catalog.get("apis") or [])
        )

        identity = self.inventory.get_guidance_identity()
        stamp = self.catalog.get("source_stamp") or {}
        self.assertEqual(stamp.get("confirmed_on"), "2026-12-17")
        self.assertIn(str(stamp.get("authorize_net")), identity)
        self.assertIn(str(stamp.get("vas")), identity)
        self.assertIn(str(stamp.get("vas_smb")), identity)
        self.assertIn("Sandbox", identity)
        self.assertIn("Production", identity)
        required_line = next(line for line in identity.splitlines() if line.startswith("- Required tools:"))
        catalog_at = required_line.index("`get_catalog_endpoint`")
        sample_at = required_line.index("`get_api_sample`")
        plan_at = required_line.index("`draft_move_plan`")
        template_at = required_line.index("`get_code_template`")
        propose_at = required_line.index("`propose_file_writes`")
        check_at = required_line.index("`check_replacement`")
        compile_at = required_line.index("`get_compile_test_commands`")
        checklist_at = required_line.index("`get_move_checklist`")
        self.assertLess(plan_at, catalog_at)
        self.assertLess(catalog_at, sample_at)
        self.assertLess(sample_at, template_at)
        self.assertLess(template_at, propose_at)
        self.assertLess(propose_at, check_at)
        self.assertLess(check_at, compile_at)
        self.assertLess(compile_at, checklist_at)
        self.assertIn("`gather_anet_excerpts`", required_line)
        self.assertLess(WORKFLOW_PROMPT.index("`get_catalog_endpoint`"), WORKFLOW_PROMPT.index("`get_api_sample`"))
        self.assertLess(WORKFLOW_PROMPT.index("`propose_file_writes`"), WORKFLOW_PROMPT.index("`check_replacement`"))
        self.assertLess(WORKFLOW_PROMPT.index("`check_replacement`"), WORKFLOW_PROMPT.index("`get_compile_test_commands`"))
        skill = read_skill_text()
        self.assertLess(skill.index("`get_catalog_endpoint`"), skill.index("`get_api_sample`"))
        self.assertLess(skill.index("`propose_file_writes`"), skill.index("`check_replacement`"))
        self.assertLess(skill.index("`check_replacement`"), skill.index("`get_compile_test_commands`"))

        sample = self.coverage.get_api_sample("payment_sale", "sandbox")
        self.assertIn("Sandbox", sample)
        self.assertIn("Environment: Sandbox", sample)
        sample_prod = self.coverage.get_api_sample("payment_sale", "production")
        self.assertIn("Environment: Production", sample_prod)

        refund_path = "/pts/v2/payments/{id}/refunds"
        refund_replies = (
            self.coverage.get_field_map("AIM"),
            self.coverage.get_integration_flow("aim", "sandbox"),
            self.coverage.get_api_sample("payment_refund", "sandbox"),
            self.blueprint.suggest_code_changes(
                focus="payments",
                language="python",
                auth_mode="shared_secret",
                answers=json.dumps(AIM_START),
            ),
        )
        for out in refund_replies:
            self.assertIn(refund_path, out)
            self.assertNotIn("/pts/v2/captures/{id}/refunds", out)
            self.assertNotIn("/pts/v2/captures/{captureId}/refunds", out)
        self.assertEqual((self.catalog.get("refund_path") or {}).get("path"), refund_path)

        unknown = self.coverage.get_integration_flow("aim", "nope")
        self.assertIn("`sandbox`", unknown)
        self.assertIn("`production`", unknown)
        self.assertNotIn("`cas`", unknown)
        unknown_sample = self.coverage.get_api_sample("payment_refund", "nope")
        self.assertNotIn("`cas`", unknown_sample)

        env_from_alias = self.blueprint.get_environment_guide("cas")
        self.assertIn("Sandbox", env_from_alias)
        self.assertIn("`sandbox`", env_from_alias)
        self.assertIn(ApiHosts.VAS_CAS, env_from_alias)
        self.assertNotIn("`cas`", env_from_alias)
        overview = self.blueprint.get_environment_guide("overview")
        self.assertNotIn("`cas`", overview)
        self.assertIn(ApiHosts.VAS_CAS, overview)
        apitest = self.blueprint.get_environment_guide("apitest")
        self.assertNotIn("`cas`", apitest)
        self.assertIn(ApiHosts.VAS_CAS, apitest)
        self.assertIn(ApiHosts.VAS_PRODUCTION, apitest)

        flow_from_alias = self.coverage.get_integration_flow(
            "flex",
            "cas",
            files=json.dumps(
                [
                    {
                        "path": "public/index.html",
                        "excerpt": (
                            "SIM fingerprint x_fp_hash x_fp_sequence x_fp_timestamp x_login "
                            "https://test.authorize.net/gateway/transact.dll x_amount 19.99"
                        ),
                    }
                ]
            ),
            answers=json.dumps({"uc_cannot": "yes"}),
        )
        self.assertIn("Sandbox", flow_from_alias)
        self.assertIn(ApiHosts.VAS_CAS, flow_from_alias)
        self.assertNotIn("`cas`", flow_from_alias)

        inventory = self.migration.get_host_inventory()
        self.assertIn("https://apitest.visaacceptance.com", inventory)
        self.assertIn("https://api.visaacceptance.com", inventory)
        self.assertEqual((self.catalog.get("hosts") or {}).get("vas", {}).get("sandbox"), ApiHosts.VAS_CAS)
        self.assertEqual((self.catalog.get("hosts") or {}).get("vas", {}).get("production"), ApiHosts.VAS_PRODUCTION)
        self.assertTrue(WORKFLOW_PROMPT.strip().startswith("You are integrating"))
        self.assertIn("inventory_anet_integration", WORKFLOW_PROMPT)
        self.assertIn("get_catalog_endpoint", WORKFLOW_PROMPT)
        self.assertIn("Ask the open questions", WORKFLOW_PROMPT)
        overview = self.migration.get_integration_overview()
        self.assertNotIn("September 2026", overview)
        self.assertIn("JWT only", overview)

    def test_language_unanswered_and_placeholders(self) -> None:
        import json

        asked = self.migration.get_code_template("basic_payment")
        self.assertIn("Which language should the coding start use?", asked)
        self.assertIn("Coding start refused", asked)
        self.assertNotIn("```python", asked)
        self.assertNotIn("```js", asked)
        asked_suggest = self.blueprint.suggest_code_changes(
            style="custom", auth_mode="jwt", focus="AIM"
        )
        self.assertIn("Which language should the coding start use?", asked_suggest)
        self.assertNotIn("```python", asked_suggest)
        self.assertNotIn("basic_payment (Python", asked_suggest)

        sim_files = json.dumps(
            [
                {
                    "path": "public/index.html",
                    "excerpt": "Amount: 1.00 USD. Gateway https://test.authorize.net/gateway/transact.dll",
                },
                {
                    "path": "src/index.js",
                    "excerpt": (
                        'x_login x_method: "CC" x_type: "AUTH_CAPTURE" x_amount: "1.00" '
                        "x_fp_sequence x_fp_timestamp x_fp_hash fingerprint"
                    ),
                },
            ]
        )
        refused_start = self.migration.get_code_template(
            "basic_payment", files=sim_files, jwt_form="shared_secret"
        )
        self.assertIn("Coding start refused", refused_start)
        self.assertNotIn("```", refused_start)
        from_inventory = self.migration.get_code_template(
            "uc_session",
            files=sim_files,
            language="node",
            jwt_form="shared_secret",
            answers=json.dumps(
                {
                    "country": "US",
                    "locale": "en_US",
                    "origin": "https://checkout.example",
                    "receipt_url": "https://checkout.example/receipt",
                    "cancel_url": "https://checkout.example/cancel",
                    "checkout_layout": "embedded",
                    "secret_store": "env",
                    "environment": "sandbox",
                    "partner_integration": "no",
                }
            ),
        )
        self.assertIn("uc_session", from_inventory)
        self.assertIn("POST", from_inventory)
        self.assertIn("/uc/v1/sessions", from_inventory)
        self.assertNotIn("4111111111111111", from_inventory)
        self.assertNotIn("10.00", from_inventory)
        self.assertNotIn('"USD"', from_inventory)
        answered = self.blueprint.suggest_code_changes(
            style="custom",
            auth_mode="shared_secret",
            focus="AIM",
            answers=json.dumps(AIM_START),
        )
        self.assertIn("Language: `python`", answered)
        jwt_only_lang = self.blueprint.suggest_code_changes(
            style="custom",
            auth_mode="jwt",
            focus="AIM",
            answers=json.dumps({"language": "python"}),
        )
        self.assertIn("Which JWT form", jwt_only_lang)
        self.assertNotIn("Language: `python`", jwt_only_lang)
        passed = self.migration.get_code_template(
            "uc_session",
            language="node",
            jwt_form="shared_secret",
            answers=json.dumps({**SIM_START, "language": "node"}),
        )
        self.assertIn("Node.js sketch", passed)
        self.assertNotIn("21.00", passed)
        self.assertNotIn("PANENTRY", passed)
        self.assertNotIn("https://merchant.example", passed)
        template_needs_form = self.migration.get_code_template(
            "basic_payment", language="python"
        )
        self.assertIn("Which JWT form", template_needs_form)
        self.assertNotIn("```python", template_needs_form)

        merchant_values = (
            "10.00",
            "21.00",
            "12.00",
            "15.00",
            "25.00",
            "USD",
            "4111111111111111",
            "1 Market St",
            "San Francisco",
            "94105",
            "buyer@example.com",
            "ANET_MIGRATION_DEMO",
            "ORDER-PLACEHOLDER",
            "https://merchant.example",
            "en_US",
            "2026-12-16",
            "2026-12-31",
        )
        python_start = self.migration.get_code_template(
            "basic_payment",
            language="python",
            jwt_form="shared_secret",
            answers=json.dumps(SIM_START),
        )
        for value in merchant_values:
            if value in {"USD", "en_US"}:
                continue
            self.assertNotIn(value, python_start, value)
        self.assertIn("uc_session", python_start)
        self.assertIn("POST /uc/v1/sessions", python_start)
        self.assertNotIn("4111111111111111", python_start)
        rest_sdk_start = self.migration.get_code_template(
            "basic_payment",
            language="python",
            jwt_form="rest_sdk",
            answers=json.dumps(
                {
                    **SIM_START,
                    "jwt_form": "rest_sdk",
                    "sdk_signing_key": "shared secret key pair",
                    "sdk_new_package": "no",
                    "sdk_tls_proxy": "no",
                }
            ),
        )
        self.assertIn("Official REST Client SDK resources", rest_sdk_start)
        self.assertIn("https://developer.visaacceptance.com/resources/rest-api-sdks.html", rest_sdk_start)
        self.assertNotIn("4111111111111111", rest_sdk_start)
        self.assertNotIn("```python", rest_sdk_start)

        for row in self.guidance.get("samples") or []:
            sample_id = str(row.get("id"))
            out = self.coverage.get_api_sample(sample_id, "sandbox")
            lowered = out.lower()
            self.assertIn("placeholders are not merchant facts", lowered, sample_id)
            for value in merchant_values:
                self.assertNotIn(value, out, f"{sample_id}:{value}")
            self.assertNotIn("4111111111111111", out, sample_id)

        plan = self.inventory.draft_migration_plan(
            files=sim_files,
            jwt_form="shared_secret",
            destination="Unified Checkout",
        )
        self.assertIn("Do not start from `basic_payment`", plan)
        sim_suggest = self.blueprint.suggest_code_changes(
            style="hosted",
            auth_mode="shared_secret",
            focus="SIM",
            language="node",
            answers=json.dumps({**SIM_START, "language": "node"}),
        )
        self.assertIn("`uc_session`", sim_suggest)
        self.assertNotIn("start a SIM replacement from `basic_payment`", sim_suggest.lower())

        codes = self.migration.get_response_code_guide()
        self.assertIn("DECLINED", codes)
        self.assertIn("https://developer.visaacceptance.com/api/reference/response-codes.html", codes)
        self.assertIn("https://developer.visaacceptance.com/hello-world/testing-guide.html", codes)
        self.assertIn(
            "https://docs.visaacceptance.com/experience/merchant/payments/payments-enterprise/get-started-payments/",
            codes,
        )
        self.assertIn(
            "https://docs.visaacceptance.com/experience/merchant/checkout/unified-checkout/testing/test-cards/test-cards/",
            codes,
        )
        self.assertIn("does not copy those card tables", codes)
        self.assertNotIn("4111111111111111", codes)
        self.assertNotIn("4111 1111 1111 1111", codes)
        self.assertNotIn("4622 9431 2701 3705", codes)

    def test_companion_detection_from_code_signals(self) -> None:
        import json

        sim_with_cim = self.inventory.inventory_anet_integration(
            json.dumps(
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
                            "fingerprint. createCustomerProfileRequest customerProfileId"
                        ),
                    },
                ]
            )
        )
        self.assertIn("Detected product: `SIM`", sim_with_cim)
        self.assertIn("`CIM`", sim_with_cim)
        self.assertIn("createCustomerProfileRequest", sim_with_cim)
        self.assertIn("Current integration: `SIM`", sim_with_cim)
        self.assertIn("official PCI-compliant data transfer", sim_with_cim)
        self.assertIn("does not invent those steps", sim_with_cim)
        self.assertIn("get_integration_flow` with `cim_to_tms", sim_with_cim)
        self.assertIn("Unified Checkout", self.inventory.draft_migration_plan(
            files=json.dumps(
                [
                    {
                        "path": "public/index.html",
                        "excerpt": "Amount: 1.00 USD. Gateway https://test.authorize.net/gateway/transact.dll",
                    },
                    {
                        "path": "src/index.js",
                        "excerpt": (
                            "x_login, x_type: \"AUTH_CAPTURE\", x_amount: \"1.00\", "
                            "x_fp_sequence, x_fp_timestamp, x_fp_hash, fingerprint. "
                            "createCustomerProfileRequest"
                        ),
                    },
                ]
            )
        ))

        cases = (
            ("CIM", "createCustomerProfileRequest", "official PCI-compliant data transfer"),
            ("ARB", "ARBCreateSubscriptionRequest", "Do not teach ARB numeric limits"),
            ("reporting", "getSettledBatchListRequest", "follows the current integration"),
            ("wallets", "COMMON.APPLE.INAPP.PAYMENT", "follows the current integration"),
            ("PayPal", "paypalLc successURL", "follows the current integration"),
            ("payer_authentication", "cardholderAuthenticationValue", "follows the current integration"),
            ("AVS", "avsResultCode", "card-payment path"),
            ("CVV", "cardCode cvvResultCode", "card-payment path"),
        )
        for companion_id, excerpt, needle in cases:
            out = self.inventory.inventory_anet_integration(
                json.dumps([{"path": "charge.json", "excerpt": excerpt}])
            )
            self.assertIn(f"`{companion_id}`", out, companion_id)
            self.assertIn(needle, out, companion_id)
            if companion_id == "reporting":
                self.assertIn("Destination id: `reporting`", out, companion_id)
                self.assertIn("related VAS reporting REST", out, companion_id)
            else:
                self.assertIn("Do not invent a destination", out, companion_id)
            self.assertNotIn("7 and 365", out)
            self.assertNotIn("12 months", out)
            self.assertNotIn("365 days", out)
            if companion_id == "ARB":
                self.assertIn("get_integration_flow` with `arb_to_rbs", out)

        bare_bill_to = self.inventory.inventory_anet_integration(
            json.dumps(
                [
                    {
                        "path": "charge.json",
                        "excerpt": 'orderInformation.billTo.firstName "Ada" billTo.address1',
                    }
                ]
            )
        )
        self.assertNotIn("`AVS`", bare_bill_to)
        self.assertIn("(none shown from code signals)", bare_bill_to)

        hint_only = self.inventory.inventory_anet_integration(
            json.dumps([{"path": "notes.txt", "excerpt": "merchant checkout notes"}]),
            hint="CIM",
        )
        self.assertNotIn("`CIM` (Customer Information Manager)", hint_only)
        self.assertIn("Hint was not enough", hint_only)

        folder_only = self.inventory.inventory_anet_integration(
            json.dumps(
                [
                    {
                        "path": "CIM/ARB/profiles.xml",
                        "excerpt": "<createTransactionRequest></createTransactionRequest>",
                    }
                ]
            )
        )
        self.assertIn("Detected product: `ANET API`", folder_only)
        self.assertIn("(none shown from code signals)", folder_only)
        self.assertNotIn("`CIM` (Customer Information Manager)", folder_only)
        self.assertNotIn("`ARB` (Automatic Recurring Billing)", folder_only)

    def test_demo_material_stays_outside_the_catalog(self) -> None:
        demo = self.guidance.get("demo_material") or {}
        self.assertFalse(demo.get("in_catalog"))
        rule = str(demo.get("rule") or "")
        self.assertIn("separate demo material", rule)
        self.assertIn("No folder named ANET Demos is assumed", rule)
        catalog_text = json_dumps_catalogs(self.catalog, self.guidance)
        for banned in (
            "C:\\\\Users",
            "ANET_SIGNATURE_KEY=",
            "DEMO_AMOUNT",
            "-----BEGIN",
        ):
            self.assertNotIn(banned, catalog_text)
        inventory = self.inventory.inventory_anet_integration(
            '[{"path":"public/index.html","excerpt":"Amount: 1.00 USD https://test.authorize.net/gateway/transact.dll"},'
            '{"path":"src/index.js","excerpt":"x_login x_type: \\"AUTH_CAPTURE\\" x_amount: \\"1.00\\" '
            'x_fp_sequence x_fp_timestamp x_fp_hash fingerprint"}]'
        )
        self.assertIn("Demo material stays outside the catalog", inventory)
        self.assertIn("No folder named ANET Demos is assumed", inventory)
        detection = self.guidance.get("companion_detection") or {}
        ids = [row.get("id") for row in detection.get("companions") or []]
        self.assertEqual(
            ids,
            ["CIM", "ARB", "reporting", "wallets", "PayPal", "payer_authentication", "AVS", "CVV"],
        )
        self.assertEqual(detection.get("source_url"), "https://developer.authorize.net/api/reference/index.html")
        avs = next(row for row in detection.get("companions") or [] if row.get("id") == "AVS")
        self.assertNotIn("billTo", avs.get("signals") or [])

    def test_scoped_replacement_check(self) -> None:
        sim_source = json.dumps(
            [
                {
                    "path": "public/index.html",
                    "excerpt": "Amount: 1.00 USD. Gateway https://test.authorize.net/gateway/transact.dll",
                },
                {
                    "path": "src/index.js",
                    "excerpt": (
                        'x_login, x_method: "CC", x_type: "AUTH_CAPTURE", x_amount: "1.00", '
                        "x_fp_sequence, x_fp_timestamp, x_fp_hash, fingerprint"
                    ),
                },
            ]
        )
        aim_source = json.dumps(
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
        aim_replacement = json.dumps(
            [
                {
                    "path": "charge.js",
                    "excerpt": (
                        "POST https://apitest.visaacceptance.com/pts/v2/payments "
                        "processingInformation.capture true amount 4.50 currency from answer. "
                        "encryptedRequest encryptedResponse RSA-OAEP-256 "
                        "There is no dual run."
                    ),
                }
            ]
        )
        aim = self.inventory.check_replacement(
            files=aim_replacement,
            product="ANET API",
            source_files=aim_source,
            answers=json.dumps({"amount": "4.50", "follow_on": "none"}),
        )
        self.assertIn("Unified Checkout session checks: not applied", aim)
        self.assertIn("Payment follow-on checks: applied", aim)
        self.assertNotIn("Session field missing", aim)
        self.assertNotIn("MLE shapes missing", aim)
        self.assertNotIn("dual run", aim.lower().split("## flags", 1)[-1] if "## flags" in aim.lower() else "")
        self.assertIn("No replacement flags", aim)

        sim_ok = self.inventory.check_replacement(
            files=json.dumps(
                [
                    {
                        "path": "session.js",
                        "excerpt": (
                            "POST https://apitest.visaacceptance.com/uc/v1/sessions "
                            "allowedPaymentTypes clientVersion country locale "
                            "targetOrigins https://checkout.example amount 1.00 "
                            "encryptedRequest encryptedResponse RSA-OAEP-256 "
                            "processingInformation.capture true AUTH_CAPTURE "
                            "https://checkout.example/receipt https://checkout.example/cancel "
                            "There is no dual run."
                        ),
                    }
                ]
            ),
            product="SIM",
            source_files=sim_source,
            answers=json.dumps(
                {
                    "amount": "1.00",
                    "origin": "https://checkout.example",
                    "receipt_url": "https://checkout.example/receipt",
                    "cancel_url": "https://checkout.example/cancel",
                }
            ),
        )
        self.assertIn("Unified Checkout session checks: applied", sim_ok)
        self.assertIn("No replacement flags", sim_ok)
        self.assertNotIn("mentions a dual run", sim_ok)

        sim_missing = self.inventory.check_replacement(
            files=json.dumps(
                [
                    {
                        "path": "session.js",
                        "excerpt": (
                            "POST https://apitest.visaacceptance.com/uc/v1/sessions amount 1.00. "
                            "There is no dual run."
                        ),
                    }
                ]
            ),
            source_files=sim_source,
            answers=json.dumps({"amount": "1.00"}),
        )
        self.assertIn("Session field missing: allowedpaymenttypes.", sim_missing)
        self.assertNotIn("Session field missing: clientversion.", sim_missing)
        self.assertIn("MLE shapes missing on the session POST.", sim_missing)

        leftover = self.inventory.check_replacement(
            files=json.dumps(
                [
                    {
                        "path": "charge.js",
                        "excerpt": (
                            "POST https://apitest.visaacceptance.com/pts/v2/payments "
                            "processingInformation.capture true amount 4.50 "
                            "createTransactionRequest still posts to https://apitest.authorize.net/xml/v1/request.api "
                            "There is no dual run."
                        ),
                    }
                ]
            ),
            product="ANET API",
            source_files=aim_source,
            answers=json.dumps({"amount": "4.50"}),
        )
        self.assertIn("Remaining Authorize.Net payment path is still beside the VAS path.", leftover)
        self.assertNotIn("mentions a dual run", leftover)

        signature = self.inventory.check_replacement(
            files=json.dumps(
                [
                    {
                        "path": "charge.js",
                        "excerpt": (
                            "POST https://apitest.visaacceptance.com/pts/v2/payments "
                            "v-c-date HTTP Signature amount 4.50 capture true"
                        ),
                    }
                ]
            ),
            product="AIM",
            answers=json.dumps({"amount": "4.50"}),
        )
        self.assertIn("request-signature", signature)

        refused = self.inventory.check_replacement(
            files=aim_replacement,
            product="AIM",
            answers=json.dumps({"jwt_form": "http_signature", "amount": "4.50"}),
        )
        self.assertIn("JWT only", refused)
        self.assertNotIn("Replacement check", refused)

        assumed = self.inventory.check_replacement(
            files=json.dumps(
                [
                    {
                        "path": "charge.js",
                        "excerpt": (
                            "POST https://apitest.visaacceptance.com/pts/v2/payments "
                            'totalAmount "10.00" currency "USD" card 4111111111111111 '
                            "processingInformation.capture true There is no dual run."
                        ),
                    }
                ]
            ),
            product="ANET API",
            source_files=aim_source,
        )
        self.assertIn("Merchant value was not supplied: sample amount.", assumed)
        self.assertIn("Merchant value was not supplied: a currency code.", assumed)
        self.assertIn("Merchant value was not supplied: a card number.", assumed)
        self.assertNotIn("4111111111111111", assumed)
        self.assertNotIn("`10.00`", assumed)
        self.assertNotIn("`USD`", assumed)

        webhook = self.inventory.check_replacement(
            files=json.dumps(
                [
                    {
                        "path": "webhooks.js",
                        "excerpt": (
                            "Subscribe POST https://apitest.visaacceptance.com/notification-subscriptions/v2/webhooks "
                            "There is no dual run."
                        ),
                    }
                ]
            ),
            product="Silent Post",
            source_files=json.dumps(
                [
                    {
                        "path": "silent-post.js",
                        "excerpt": "Silent Post handler reads x_response_code from the Authorize.Net silent post",
                    }
                ]
            ),
        )
        self.assertIn("Unified Checkout session checks: not applied", webhook)
        self.assertNotIn("Session field missing", webhook)
        self.assertIn("No replacement flags", webhook)


    def test_catalog_endpoint_detail(self) -> None:
        import json

        hubs = (
            "https://developer.authorize.net",
            "https://docs.visaacceptance.com/vas/experience/",
            "https://docs.visaacceptance.com/smb/experience/",
        )
        uc = self.coverage.get_catalog_endpoint("POST /uc/v1/sessions")
        for needle in (
            "allowedPaymentTypes",
            "clientVersion",
            "omit by default",
            "country",
            "locale",
            "totalAmount",
            "currency",
            "targetOrigins",
            "required by this guide",
            "https",
            "capture-context JWT",
            "clientLibrary",
            "clientLibraryIntegrity",
            "Ready for coding start: `no`",
            "Confirmed on: 2026-12-17",
        ):
            self.assertIn(needle, uc)
        for hub in hubs:
            self.assertIn(hub, uc)
        self.assertIn("Do not copy the minimum example", uc)
        self.assertIn("http://localhost:8080", uc)
        self.assertNotIn('"targetOrigins": ["http://localhost:8080"]', uc)
        self.assertNotIn("21.00", uc)
        self.assertIn("ask", uc.lower())

        answered = self.coverage.get_catalog_endpoint(
            "uc_session",
            answers=json.dumps(
                {
                    "country": "CA",
                    "locale": "en_CA",
                    "origin": "https://checkout.example",
                    "client_version": "1.0",
                    "allowedPaymentTypes": ["PANENTRY"],
                    "amount": "1.00",
                    "currency": "USD",
                }
            ),
        )
        self.assertIn("from answer", answered)
        self.assertIn("https://checkout.example", answered)
        self.assertIn("Ready for coding start: `yes`", answered)
        self.assertIn("Do not copy the minimum example", answered)
        self.assertNotIn('"targetOrigins": ["http://localhost:8080"]', answered)

        bad_origin = self.coverage.get_catalog_endpoint(
            "uc_session",
            answers=json.dumps({"origin": "http://localhost:8080"}),
        )
        self.assertIn("https", bad_origin)
        self.assertIn("Ready for coding start: `no`", bad_origin)

        sim_files = json.dumps(
            [
                {
                    "path": "public/index.html",
                    "excerpt": "Amount: 1.00 USD. Gateway https://test.authorize.net/gateway/transact.dll",
                },
                {
                    "path": "src/index.js",
                    "excerpt": (
                        'x_login x_amount: "1.00" x_type: "AUTH_CAPTURE" x_fp_hash '
                        "x_fp_sequence x_fp_timestamp fingerprint"
                    ),
                },
            ]
        )
        inventoried = self.coverage.get_catalog_endpoint("uc_session", files=sim_files)
        self.assertIn("from inventory", inventoried)
        self.assertIn("1.00", inventoried)
        self.assertIn("Ready for coding start: `no`", inventoried)
        self.assertIn("country", inventoried.lower())

        self.assertIn("MLE applicability", uc)
        self.assertIn("RSA-OAEP-256", uc)

        pan_answered = self.coverage.get_catalog_endpoint(
            "payment_sale",
            answers=json.dumps(
                {
                    "amount": "1.00",
                    "currency": "USD",
                    "card_number": "4111111111111111",
                    "securityCode": "987",
                }
            ),
        )
        self.assertIn("supplied; value not printed", pan_answered)
        self.assertNotIn("4111111111111111", pan_answered)
        self.assertNotIn("987", pan_answered)

        refund = self.coverage.get_catalog_endpoint("payment_refund")
        self.assertIn("/pts/v2/payments/{id}/refunds", refund)
        self.assertNotIn("/pts/v2/captures/", refund)
        self.assertIn("MLE applicability", refund)

        payment = self.coverage.get_catalog_endpoint("payment_sale")
        for needle in (
            "orderInformation.amountDetails.totalAmount",
            "orderInformation.amountDetails.currency",
            "orderInformation.billTo.email",
            "paymentInformation.card.number",
            "processingInformation.capture",
            "Ready for coding start: `no`",
            "https://developer.visaacceptance.com/docs/vas/en-us/payments/developer/ctv/rest/payments/payments-processing-basic-intro/payments-processing-basic-sale-intro/payments-processing-basic-sale-reqfields.html",
        ):
            self.assertIn(needle, payment)
        self.assertNotIn("4111111111111111", payment)
        self.assertIn("ask", payment.lower())

        auth_only = self.coverage.get_catalog_endpoint(
            "payment_sale",
            answers=json.dumps({"sale_type": "AUTH_ONLY"}),
        )
        self.assertIn("processingInformation.capture", auth_only)
        self.assertIn("false", auth_only)

        token = self.coverage.get_catalog_endpoint("payment_token")
        self.assertIn("tokenInformation.transientTokenJwt", token)
        self.assertIn("does not post a PAN", token)

        echeck = self.coverage.get_catalog_endpoint("echeck_debit")
        self.assertIn("paymentInformation.paymentType.name", echeck)
        self.assertIn("check", echeck)
        self.assertNotIn("cybersource.com", echeck)
        self.assertIn("Do not assume USD", echeck)
        self.assertIn("Do not assume USD or US", echeck)

        tms = self.coverage.get_catalog_endpoint("POST /tms/v2/customers")
        self.assertIn("buyerInformation.merchantCustomerID", tms)
        self.assertIn("official pci-compliant data transfer", tms.lower())
        instrument = self.coverage.get_catalog_endpoint("tms_payment_instrument")
        self.assertIn("card.type", instrument)
        self.assertIn("/tms/v2/customers/{customerTokenId}/payment-instruments", instrument)

        plan = self.coverage.get_catalog_endpoint("POST /rbs/v1/plans")
        self.assertIn("planInformation.billingPeriod.unit", plan)
        self.assertIn("Do not teach ARB numeric limits", plan)
        subscription = self.coverage.get_catalog_endpoint("rbs_subscription")
        self.assertIn("subscriptionInformation.startDate", subscription)
        self.assertIn("paymentInformation.customer.id", subscription)

        search = self.coverage.get_catalog_endpoint("POST /tss/v2/searches")
        self.assertIn("`query`", search)
        self.assertIn("`sort`", search)
        details = self.coverage.get_catalog_endpoint("GET /tss/v2/transactions/{id}")
        self.assertIn("{id}", details)

        webhook = self.coverage.get_catalog_endpoint("webhook_subscribe")
        for needle in (
            "description",
            "organizationId",
            "products.productId",
            "products.eventTypes",
            "securityPolicy.securityType",
            "webhookUrl",
            "healthCheckUrl",
            "payments.authorization.status.accepted",
            "uc.orders.transactionresults",
            "Do not invent a webhook product id",
        ):
            self.assertIn(needle, webhook)

        paylink = self.coverage.get_catalog_endpoint("pay_by_link_pointer")
        self.assertIn("@visaacceptance/mcp", paylink)
        self.assertIn("Pointer only", paylink)

        unknown = self.coverage.get_catalog_endpoint("POST /not-a-catalog-path")
        self.assertIn("Unknown topic", unknown)
        self.assertIn("does not invent a path", unknown)
        self.assertIn("uc_session", unknown)
        self.assertNotIn("Invented endpoint", unknown)

        boarding = self.coverage.get_catalog_endpoint("POST /boarding/v1/registrations")
        self.assertIn("out of this guide", boarding.lower())

        source = self.guidance.get("catalog_source") or {}
        self.assertEqual(source.get("confirmed_on"), "2026-12-17")
        self.assertEqual((source.get("official_hubs") or {}).get("vas"), hubs[1])
        self.assertTrue(self.endpoints.get("endpoints"))


    def test_unknown_topic_shape_and_catalog_path_refusal(self) -> None:
        import json

        unknown_flow = self.coverage.get_integration_flow("not-a-flow", "sandbox")
        self.assertIn("Unknown topic `not-a-flow`", unknown_flow)
        payload = json.loads(unknown_flow.split("```json", 1)[1].split("```", 1)[0])
        self.assertEqual(payload["unknown"], "not-a-flow")
        self.assertTrue(payload.get("available"))
        unknown_path = self.coverage.get_api_sample("POST /invented/v9/payments", "sandbox")
        self.assertIn("Unknown topic `POST /invented/v9/payments`", unknown_path)
        path_payload = json.loads(unknown_path.split("```json", 1)[1].split("```", 1)[0])
        self.assertEqual(path_payload["unknown"], "POST /invented/v9/payments")
        self.assertIn("POST /uc/v1/sessions", path_payload["available"])
        self.assertNotIn("POST /invented/v9/payments", path_payload["available"])

    def test_partner_ask_secret_store_and_logging(self) -> None:
        import json

        sim_files = json.dumps(
            [
                {
                    "path": "public/index.html",
                    "excerpt": "Amount: 1.00 USD. Gateway https://test.authorize.net/gateway/transact.dll",
                },
                {
                    "path": "src/index.js",
                    "excerpt": 'x_login x_method: "CC" x_type: "AUTH_CAPTURE" x_amount: "1.00" x_fp_hash fingerprint',
                },
            ]
        )
        inventory = self.inventory.inventory_anet_integration(files=sim_files)
        self.assertIn("## Partner integration", inventory)
        self.assertIn("Ask whether this is a partner", inventory)
        self.assertIn("## Secret store", inventory)
        self.assertIn("Do not log the capture-context JWT", inventory)
        unanswered_partner = dict(SIM_START)
        unanswered_partner.pop("partner_integration")
        partner_ask = self.migration.get_code_template(
            "partner_solution_id", answers=json.dumps(unanswered_partner)
        )
        self.assertIn("Ask whether this is a partner", partner_ask)
        self.assertNotIn("4111111111111111", partner_ask)

    def test_router_skill_and_mcp_resources(self) -> None:
        folder = skill_dir()
        self.assertEqual(folder, ROOT / "skills" / "anet-to-vas-smb-move")
        self.assertTrue((folder / "SKILL.md").is_file())
        self.assertFalse((ROOT / "skills" / "SKILL.md").exists())
        self.assertFalse((folder / "migration-skills.md").exists())
        for relative in REFERENCE_FILES:
            self.assertTrue((folder / relative).is_file(), relative)

        skill = read_skill_text()
        self.assertTrue(skill.startswith("---\n"))
        self.assertIn("name: anet-to-vas-smb-move", skill)
        for needle in (
            "Authorize.Net",
            "ANET",
            "x_fp_hash",
            "createTransactionRequest",
            "Accept.js",
            "Unified Checkout migration",
            "SIM",
            "AIM",
            "Silent Post",
            "CIM",
            "ARB",
        ):
            self.assertIn(needle, skill)
        self.assertIn("get_catalog_endpoint", skill)
        identity_at = skill.index("get_guidance_identity")
        inventory_at = skill.index("inventory_anet_integration")
        mapping_at = skill.index("map_anet_concept")
        check_at = skill.index("check_replacement")
        self.assertLess(identity_at, inventory_at)
        self.assertLess(inventory_at, mapping_at)
        self.assertLess(mapping_at, check_at)
        for needle in (
            "Ask and wait",
            "Ask the questions `inventory_anet_integration` returned",
            "sample, a usual option, and silence are not answers",
            "JWT only",
            "JWT only",
            "no dual run",
            "Catalog facts stay in the MCP tools",
            "references/hosted-checkout.md",
            "references/direct-api.md",
            "references/webhooks.md",
            "references/companions.md",
            "references/pointer-products.md",
            "Do not load every destination reference at the start",
            "This skill owns tool order and required asks",
            "Unanswered asks win over silent defaults",
            "Official REST Client SDK",
            "https://developer.visaacceptance.com/resources/rest-api-sdks.html",
            "Do not download SDKs from this MCP",
            "does not send a payment",
        ):
            self.assertIn(needle, skill)

        hosted = read_skill_text("references/hosted-checkout.md")
        self.assertIn("uc_session", hosted)
        self.assertIn("not `basic_payment`", hosted)
        self.assertIn("capture-context JWT", hosted)
        self.assertIn("complete-result JWT", hosted)
        direct = read_skill_text("references/direct-api.md")
        self.assertIn("matching REST path", direct)
        self.assertIn("placeholder", direct)
        self.assertIn("rest-api-sdks.html", direct)
        self.assertIn("Language and JWT form must be answered", direct)
        self.assertIn("Language and JWT form must be answered", hosted)
        webhooks = read_skill_text("references/webhooks.md")
        self.assertIn("official names", webhooks)
        self.assertIn("Do not invent", webhooks)
        companions = read_skill_text("references/companions.md")
        self.assertIn("official PCI-compliant data transfer", companions)
        self.assertIn("check_replacement", companions)
        self.assertIn("Do not teach ARB numeric limits", companions)
        pointers = read_skill_text("references/pointer-products.md")
        self.assertIn("@visaacceptance/mcp", pointers)

        blob = skill
        for relative in REFERENCE_FILES:
            blob += "\n" + read_skill_text(relative)
        lowered = blob.lower()
        for forbidden in (
            "4111111111111111",
            "api.cybersource.com",
            "apitest.cybersource.com",
            "businesscenter",
            "-----begin",
            "agentic-commerce",
            "agentic commerce",
            ".dev.vars",
            "anet demos",
            "openssl",
            "hmac",
            "createauthheaders",
            "v-c-date",
            "apitest.visaacceptance.com",
            "api.visaacceptance.com",
            '"amount"',
        ):
            self.assertNotIn(forbidden, lowered, forbidden)

        prompt_names = set(getattr(mcp._prompt_manager, "_prompts", {}).keys())  # noqa: SLF001
        self.assertIn("anet_to_vas_workflow", prompt_names)
        self.assertIn("troubleshoot_vas_smb", prompt_names)

        async def _read_resources() -> dict[str, str]:
            listed = {str(item.uri) for item in await mcp.list_resources()}
            catalog_uris = {
                "catalog://blueprints",
                "catalog://product_mapping_table",
                "catalog://vas_smb_apis",
                "catalog://host_inventory",
            }
            self.assertEqual(listed, set(SKILL_RESOURCE_URIS) | catalog_uris)
            out: dict[str, str] = {}
            for uri, relative in SKILL_RESOURCE_URIS.items():
                contents = await mcp.read_resource(uri)
                text = contents[0].content
                if isinstance(text, bytes):
                    text = text.decode("utf-8")
                self.assertEqual(contents[0].mime_type, "text/markdown")
                self.assertEqual(text, read_skill_text(relative), uri)
                out[uri] = text
            return out

        resources = asyncio.run(_read_resources())
        self.assertEqual(resources["skill://anet-to-vas-smb-move"], skill)

        package_data = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        # Packaging (0.7.0): the wheel bundles the repo skill at build time; a checkout still wins.
        self.assertIn(
            'anet_vas_smb_mcp = ["config/*.json", "bundled_skills/**/*.md"]',
            package_data,
        )

    def test_supervised_migration_surfaces(self) -> None:
        import json
        import tempfile

        aim_source = json.dumps(
            [
                {
                    "path": "charge.py",
                    "excerpt": (
                        "createTransactionRequest AUTH_CAPTURE amount 4.50 "
                        "https://apitest.authorize.net/xml/v1/request.api "
                        "createCustomerProfileRequest customerProfileId "
                        "VAS_SMB_P12_PATH = '.p12'"
                    ),
                }
            ]
        )
        inventory = self.inventory.inventory_anet_integration(files=aim_source)
        self.assertIn("`cim_arb_manual_move_ack`", inventory)
        self.assertIn("official PCI-compliant data transfer", inventory)

        blocked = self.inventory.check_replacement(
            files=json.dumps(
                [
                    {
                        "path": "charge.js",
                        "excerpt": (
                            "POST https://apitest.visaacceptance.com/pts/v2/payments "
                            "processingInformation.capture true amount 4.50. There is no dual run."
                        ),
                    }
                ]
            ),
            product="ANET API",
            source_files=aim_source,
            answers=json.dumps({"amount": "4.50"}),
        )
        self.assertIn("Pass: `no`", blocked)
        self.assertIn("CIM/ARB data-transfer acknowledgment is unanswered", blocked)
        self.assertIn("does not invent those steps", blocked)
        self.assertNotIn("Pass: `yes`", blocked)

        acked = self.inventory.check_replacement(
            files=json.dumps(
                [
                    {
                        "path": "charge.js",
                        "excerpt": (
                            "POST https://apitest.visaacceptance.com/pts/v2/payments "
                            "processingInformation.capture true amount 4.50. There is no dual run. "
                            "encryptedRequest encryptedResponse RSA-OAEP-256 "
                            # The source shows CIM, so the replacement also carries its TMS step.
                            "POST https://apitest.visaacceptance.com/tms/v2/customers"
                        ),
                    }
                ]
            ),
            product="ANET API",
            source_files=aim_source,
            answers=json.dumps({"amount": "4.50", "cim_arb_manual_move_ack": "yes"}),
        )
        self.assertIn("Pass: `yes`", acked)
        self.assertIn("Acknowledgment: received", acked)
        self.assertIn("No replacement flags", acked)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "pay.js").write_text(
                "createTransactionRequest amount 4.50 https://apitest.authorize.net/xml/v1/request.api\n",
                encoding="utf-8",
            )
            (root / ".env").write_text("SECRET=1\n", encoding="utf-8")
            (root / "keys.p12").write_bytes(b"not-a-real-p12")
            gathered = self.supervised.gather_anet_excerpts(str(root))
            self.assertIn("# Gathered excerpts", gathered)
            self.assertIn("Refused secret paths", gathered)
            self.assertIn("`.env`", gathered)
            self.assertIn("`keys.p12`", gathered)
            self.assertIn("## Inventory from gathered excerpts", gathered)
            self.assertIn("Detected product", gathered)
            self.assertNotIn("SECRET=1", gathered)

        open_refuse = self.supervised.propose_file_writes(
            proposals=json.dumps([{"path": "session.js", "content": "const amount = '<AMOUNT_FROM_ANSWER>';"}]),
            files=aim_source,
            mode="dry_run",
        )
        self.assertIn("Propose writes refused", open_refuse)
        self.assertIn("Required answers are still open", open_refuse)

        answered = {
            "environment": "sandbox",
            "language": "javascript",
            "jwt_form": "p12",
            "capture": "capture",
            "bill_to": "no",
            "follow_on": "none",
            "partner_integration": "no",
            "secret_store": "process environment variables",
            "cim_arb_manual_move_ack": "yes",
            "amount": "4.50",
            "currency": "USD",
        }
        dry = self.supervised.propose_file_writes(
            proposals=json.dumps(
                [
                    {"path": "session.js", "content": "const amount = '<AMOUNT_FROM_ANSWER>';\n"},
                    {"path": ".env", "content": "VAS_SMB_SECRET_KEY=secret\n"},
                    {
                        "path": "cim-migration.js",
                        "content": "automatically migrate cim profiles from authorize.net\n",
                    },
                    {
                        "path": "bad.js",
                        "content": 'const pan = "4111111111111111";\n',
                    },
                ]
            ),
            files=aim_source,
            answers=json.dumps(answered),
            mode="dry_run",
        )
        self.assertIn("Mode: `dry_run`", dry)
        self.assertIn("### `session.js`", dry)
        self.assertIn("Nothing was written", dry)
        self.assertIn("`.env`: secret path refused", dry)
        self.assertIn("`cim-migration.js`: CIM/ARB migration files are not invented", dry)
        self.assertIn("`bad.js`: merchant value was not supplied", dry)

        with tempfile.TemporaryDirectory() as tmp:
            apply_blocked = self.supervised.apply_file_writes(
                proposals=json.dumps([{"path": "session.js", "content": "ok\n"}]),
                files=aim_source,
                answers=json.dumps(answered),
                root=tmp,
            )
            self.assertIn("Apply blocked", apply_blocked)
            self.assertIn("write_confirm", apply_blocked)
            self.assertFalse((Path(tmp) / "session.js").exists())

            apply_ok = self.supervised.apply_file_writes(
                proposals=json.dumps([{"path": "session.js", "content": "const ok = true;\n"}]),
                files=aim_source,
                answers=json.dumps({**answered, "write_confirm": "yes"}),
                root=tmp,
            )
            self.assertIn("Wrote:", apply_ok)
            self.assertTrue((Path(tmp) / "session.js").is_file())
            self.assertEqual((Path(tmp) / "session.js").read_text(encoding="utf-8"), "const ok = true;\n")

        compile_cmds = self.supervised.get_compile_test_commands(language="python", product="AIM")
        self.assertIn("python -m compileall", compile_cmds)
        self.assertIn("python -m unittest", compile_cmds)
        self.assertIn("does not run merchant compile or test", compile_cmds)
        self.assertIn("does not send a payment", compile_cmds)
        self.assertIn("DECLINED", compile_cmds)
        self.assertNotIn("openssl", compile_cmds.lower())
        self.assertNotIn("v-c-date", compile_cmds)

        js_cmds = self.supervised.get_compile_test_commands(language="javascript")
        self.assertIn("npm test", js_cmds)
        unanswered = self.supervised.get_compile_test_commands()
        self.assertIn("Language unanswered", unanswered)


def json_dumps_catalogs(*catalogs: object) -> str:
    import json

    return json.dumps(list(catalogs))



if __name__ == "__main__":
    unittest.main()

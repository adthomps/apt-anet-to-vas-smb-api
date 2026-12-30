#!/usr/bin/env python3
"""Smoke-test blueprint/guidance tools on this checkout (no network / no secrets).

The opt-in Sandbox check is exercised on its refusal paths only, with the network seam
patched to fail, so the smoke never opens a connection.
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

# Editable install preferred; fall back to src on path.
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from tests.start_answers import AIM_START, LINK_START, SIM_START  # noqa: E402

from anet_vas_smb_mcp.prompts.guidance import WORKFLOW_PROMPT  # noqa: E402
from anet_vas_smb_mcp.server import mcp  # noqa: E402
from anet_vas_smb_mcp.services.jwt_auth import jwt_code_change_suggestions  # noqa: E402
from anet_vas_smb_mcp.tools import (  # noqa: E402
    BlueprintToolHandler,
    CoverageToolHandler,
    InventoryToolHandler,
    MigrationToolHandler,
    MoveToolHandler,
    SupervisedToolHandler,
)
from anet_vas_smb_mcp.utils.catalog import load_api_catalog, load_guidance_catalog  # noqa: E402
from anet_vas_smb_mcp.utils.constants import ApiHosts  # noqa: E402
from anet_vas_smb_mcp.utils.skill_files import (  # noqa: E402
    REFERENCE_FILES,
    SKILL_RESOURCE_URIS,
    read_skill_text,
    skill_dir,
)


def main() -> int:
    # Windows consoles default to cp1252; tool replies contain arrows and other non-ASCII text.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    load_api_catalog.cache_clear()
    load_guidance_catalog.cache_clear()
    catalog = load_api_catalog()
    guidance_catalog = load_guidance_catalog()
    m = MigrationToolHandler()
    b = BlueprintToolHandler()
    c = CoverageToolHandler()
    inv = InventoryToolHandler()
    move = MoveToolHandler()
    supervised = SupervisedToolHandler(inv)
    results: list[dict] = []

    def check(name: str, ok: bool, detail: str) -> None:
        results.append({"tool": name, "ok": ok, "detail": detail[:240]})
        status = "PASS" if ok else "FAIL"
        print(f"[{status}] {name}: {detail[:200]}")

    required_fields = catalog.get("mapping_depth_fields") or []
    incomplete = []
    for row in catalog.get("product_mappings") or []:
        missing_fields = [f for f in required_fields if not row.get(f)]
        if missing_fields:
            incomplete.append(f"{row.get('id')}:{missing_fields}")
    check(
        "catalog_mapping_depth",
        bool(required_fields)
        and not incomplete
        and len(catalog.get("product_mappings") or []) == 7,
        "fields=" + ",".join(required_fields)
        if not incomplete
        else "incomplete=" + ";".join(incomplete),
    )

    tool_names = sorted(mcp._tool_manager._tools.keys())  # noqa: SLF001
    required_tools = [
        "get_field_map",
        "get_catalog_endpoint",
        "get_integration_flow",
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
        "write_discovery_report",
        "suggest_enhancements",
        "draft_move_plan",
        "get_move_checklist",
        "export_move_backlog",
        "validate_request_payload",
        "inspect_jwt_structure",
        "inspect_uc_capture_context",
        "map_anet_response_code",
        "read_move_state",
        "save_move_state",
    ]
    missing_tools = [name for name in required_tools if name not in tool_names]
    check(
        "mcp_tool_registry",
        not missing_tools,
        f"registered={tool_names}" if not missing_tools else f"missing={missing_tools}",
    )
    listed = asyncio.run(mcp.list_tools())
    overhead = len(json.dumps([tool.model_dump(exclude_none=True) for tool in listed], ensure_ascii=True))
    overhead += len(WORKFLOW_PROMPT)
    check("mcp_list_tools_budget", overhead < 30_000, f"chars={overhead}")

    prompt_names = sorted(getattr(mcp._prompt_manager, "_prompts", {}).keys())  # noqa: SLF001
    check(
        "mcp_prompt_registry",
        "anet_to_vas_workflow" in prompt_names
        and "troubleshoot_vas_smb" in prompt_names
        and "assess_anet_repo" in prompt_names
        and "plan_mle_2027_readiness" in prompt_names
        and "audit_cutover_readiness" in prompt_names
        and "triage_post_cutover_issue" in prompt_names,
        f"prompts={prompt_names}",
    )

    folder = skill_dir()
    skill = read_skill_text()
    check(
        "router_skill_loadable",
        folder == ROOT / "skills" / "anet-to-vas-smb-move"
        and (folder / "SKILL.md").is_file()
        and "name: anet-to-vas-smb-move" in skill
        and "get_guidance_identity" in skill
        and "inventory_anet_integration" in skill
        and "check_replacement" in skill
        and "references/hosted-checkout.md" in skill
        and not (ROOT / "skills" / "SKILL.md").exists()
        and all((folder / relative).is_file() for relative in REFERENCE_FILES),
        f"skill={folder}",
    )

    async def _resource_texts() -> dict[str, str]:
        listed = {str(item.uri) for item in await mcp.list_resources()}
        texts: dict[str, str] = {"_listed": ",".join(sorted(listed))}
        for uri, relative in SKILL_RESOURCE_URIS.items():
            contents = await mcp.read_resource(uri)
            text = contents[0].content
            if isinstance(text, bytes):
                text = text.decode("utf-8")
            texts[uri] = text
            texts[f"{uri}:match"] = "yes" if text == read_skill_text(relative) else "no"
        return texts

    resource_texts = asyncio.run(_resource_texts())
    listed = set(resource_texts.get("_listed", "").split(",")) if resource_texts.get("_listed") else set()
    catalog_uris = {
        "catalog://blueprints",
        "catalog://product_mapping_table",
        "catalog://vas_smb_apis",
        "catalog://host_inventory",
    }
    resource_ok = listed == set(SKILL_RESOURCE_URIS) | catalog_uris and all(
        resource_texts.get(f"{uri}:match") == "yes" for uri in SKILL_RESOURCE_URIS
    )
    check(
        "mcp_skill_resources_match_files",
        resource_ok,
        "listed=" + ",".join(sorted(listed)),
    )

    skill_blob = skill + "".join(read_skill_text(relative) for relative in REFERENCE_FILES)
    lowered = skill_blob.lower()
    forbidden = (
        "4111111111111111",
        "api.cybersource.com",
        "businesscenter",
        "-----begin",
        "agentic-commerce",
        ".dev.vars",
        "anet demos",
        "openssl",
        "hmac",
        "apitest.visaacceptance.com",
    )
    hits = [item for item in forbidden if item in lowered]
    check(
        "skill_keeps_catalog_facts_out",
        not hits and "Catalog facts stay in the MCP tools" in skill,
        "forbidden hits=" + ",".join(hits) if hits else "no copied catalog facts",
    )

    check(
        "guidance_catalog_coverage",
        len(guidance_catalog.get("field_maps") or []) >= 13
        and len(guidance_catalog.get("flows") or []) >= 9
        and len(guidance_catalog.get("samples") or []) >= 15
        and len(guidance_catalog.get("troubleshooting") or []) >= 6,
        "field_maps/flows/samples/troubleshooting counts",
    )

    env_overview = b.get_environment_guide("overview")
    check(
        "get_environment_guide:overview_hosts",
        ApiHosts.ANET_PRODUCTION in env_overview
        and ApiHosts.ANET_SANDBOX in env_overview
        and ApiHosts.VAS_CAS in env_overview
        and ApiHosts.VAS_PRODUCTION in env_overview,
        env_overview[:220],
    )
    env_apitest = b.get_environment_guide("apitest")
    check(
        "get_environment_guide:apitest_shared_alias",
        ApiHosts.ANET_SANDBOX in env_apitest and ApiHosts.VAS_CAS in env_apitest,
        env_apitest[:220],
    )
    anet_sandbox_guide = b.get_environment_guide("anet_sandbox")
    anet_prod_guide = b.get_environment_guide("anet_production")
    check(
        "get_environment_guide:anet_hosts_not_vas",
        ApiHosts.ANET_SANDBOX in anet_sandbox_guide
        and "visaacceptance.com" not in anet_sandbox_guide
        and "cybersource.com" not in anet_sandbox_guide
        and ApiHosts.ANET_PRODUCTION in anet_prod_guide
        and "visaacceptance.com" not in anet_prod_guide
        and "cybersource.com" not in anet_prod_guide,
        anet_sandbox_guide[:220],
    )
    vas_cas_guide = b.get_environment_guide("cas")
    vas_prod_guide = b.get_environment_guide("production")
    check(
        "get_environment_guide:vas_hosts_not_anet",
        ApiHosts.VAS_CAS in vas_cas_guide
        and "authorize.net" not in vas_cas_guide
        and ApiHosts.VAS_PRODUCTION in vas_prod_guide
        and "authorize.net" not in vas_prod_guide,
        vas_cas_guide[:220],
    )

    catalog_hosts = catalog.get("hosts") or {}
    anet_hosts = catalog_hosts.get("anet") or {}
    vas_hosts = catalog_hosts.get("vas") or {}
    check(
        "catalog_hosts_stay_on_system",
        anet_hosts.get("production") == ApiHosts.ANET_PRODUCTION
        and anet_hosts.get("sandbox") == ApiHosts.ANET_SANDBOX
        and "visaacceptance.com" not in str(anet_hosts)
        and vas_hosts.get("cas") == ApiHosts.VAS_CAS
        and vas_hosts.get("production") == ApiHosts.VAS_PRODUCTION
        and "authorize.net" not in str(vas_hosts),
        json.dumps({"anet": anet_hosts, "vas": vas_hosts}),
    )

    table = m.get_product_mapping_table()
    check(
        "get_product_mapping_table",
        "SIM, DPM" in table
        and "Simple Checkout" in table
        and "Direct custom API REST" in table
        and "Direct custom API REST or Payments REST" not in table
        and "Relay Response" in table
        and "Unified Checkout and/or Webhooks" in table
        and "Silent Post" in table
        and "When to pick which product" in table
        and "What ANET pieces go away" in table
        and "Do not duplicate" in table
        and "apitest.visaacceptance.com" in table
        and ApiHosts.ANET_PRODUCTION in table
        and ApiHosts.ANET_SANDBOX in table
        and "@visaacceptance/mcp" in table,
        table.splitlines()[0] + " … " + str(len(table)) + " chars",
    )

    depth_needles = [
        "when to pick which product",
        "what anet pieces go away",
        "what replaces them",
        "auth (jwt)",
        "sandbox:",
        "production",
        "code-change hints",
        "hosted:",
        "custom:",
        "do not duplicate",
        "@visaacceptance/mcp",
        "apitest.visaacceptance.com",
        "api.visaacceptance.com",
        "jwt",
    ]

    for concept, expect, forbid in [
        ("SIM", "Unified Checkout", "Simple Checkout / Payment Button"),
        ("DPM", "Unified Checkout", None),
        ("AIM", "custom", None),
        ("SOAP", "REST", "AIM"),
        ("Simple Checkout", "Pay by Link", "Direct Post Method"),
        ("Relay Response", "and/or Webhooks", None),
        ("Silent Post", "Webhook", "Relay Response"),
        ("AcceptUI", "Unified Checkout", "Silent Post"),
    ]:
        out = m.map_anet_concept(concept)
        lowered = out.lower()
        ok = expect.lower() in lowered and (
            forbid is None or forbid.lower() not in lowered
        )
        if concept == "SOAP":
            ok = ok and ("arb" in lowered or "cim" in lowered) and "get_field_map" in lowered
            detail = out[:160]
        else:
            missing = [n for n in depth_needles if n not in lowered]
            ok = ok and not missing and "get_field_map" in lowered
            detail = out[:160] if not missing else f"missing={missing}"
        check(f"map_anet_concept:{concept}", ok, detail)

    mle = m.map_anet_concept("MLE")
    check(
        "map_anet_concept:MLE_not_silent_post",
        "no direct mapping" in mle.lower()
        and "## Locked product mappings" not in mle
        and "Silent Post → Webhooks" not in mle,
        mle[:200],
    )
    bare_api = m.map_anet_concept("API")
    check(
        "map_anet_concept:bare_API",
        "no direct mapping" in bare_api.lower() and "## Locked product mappings" not in bare_api,
        bare_api[:200],
    )
    cim_map = m.map_anet_concept("CIM")
    check(
        "map_anet_concept:CIM_companion",
        "companion mappings" in cim_map.lower()
        and "TMS /tms/v2" in cim_map
        and (
            "SOAP API" not in cim_map
            or cim_map.find("TMS /tms/v2") < cim_map.find("SOAP API")
        ),
        cim_map[:200],
    )
    arb_map = m.map_anet_concept("ARB")
    check(
        "map_anet_concept:ARB_companion",
        "companion mappings" in arb_map.lower()
        and "/rbs/" in arb_map.lower()
        and (
            "SOAP API" not in arb_map
            or arb_map.find("/rbs/") < arb_map.find("SOAP API")
        ),
        arb_map[:200],
    )

    blueprints = b.list_blueprints()
    check(
        "list_blueprints",
        "hosted_sim_dpm_to_uc_flex" in blueprints and "custom_aim_anet_api_to_rest" in blueprints,
        blueprints[:220],
    )

    bp = b.draft_integration_blueprint(
        style="hosted",
        environment="sandbox",
        auth_mode="jwt",
        focus="SIM",
        blueprint_id="hosted_sim_dpm_to_uc_flex",
    )
    check(
        "draft_integration_blueprint:sim_dpm",
        "Unified Checkout" in bp
        and "Locked product mappings" in bp
        and "modify_existing" in bp
        and "get_field_map" in bp
        and "apitest.visaacceptance.com" in bp
        and "api.visaacceptance.com" in bp,
        bp[:220],
    )

    bp_new = b.draft_integration_blueprint(
        style="custom",
        environment="production",
        auth_mode="jwt",
        focus="AIM",
        path_mode="build_new",
    )
    check(
        "draft_integration_blueprint:build_new",
        "build_new" in bp_new and "api.visaacceptance.com" in bp_new,
        bp_new[:220],
    )

    bp2 = b.draft_integration_blueprint(
        style="custom",
        environment="cas",
        auth_mode="jwt",
        focus="AIM",
        blueprint_id="custom_aim_anet_api_to_rest",
    )
    check(
        "draft_integration_blueprint:aim",
        "custom API REST" in bp2 or "/pts/v2/payments" in bp2,
        bp2[:220],
    )

    bp_hosted_default = b.draft_integration_blueprint(
        style="hosted",
        environment="sandbox",
        auth_mode="jwt",
        focus="payments",
    )
    check(
        "draft_integration_blueprint:hosted_payments_default",
        "Blueprint refused" in bp_hosted_default
        and "Inventory first" in bp_hosted_default
        and "custom_aim_anet_api_to_rest" not in bp_hosted_default,
        bp_hosted_default[:220],
    )
    bp_cim = b.draft_integration_blueprint(
        style="custom",
        environment="sandbox",
        auth_mode="jwt",
        focus="CIM",
    )
    check(
        "draft_integration_blueprint:cim",
        "custom_cim_to_tms" in bp_cim
        and "cim_to_tms" in bp_cim
        and "custom_rest_payment_refund_void" not in bp_cim,
        bp_cim[:220],
    )
    bp_arb = b.draft_integration_blueprint(
        style="custom",
        environment="sandbox",
        auth_mode="jwt",
        focus="ARB",
        blueprint_id="custom_arb_to_rbs",
    )
    check(
        "draft_integration_blueprint:arb",
        "custom_arb_to_rbs" in bp_arb
        and "arb_to_rbs" in bp_arb
        and "custom_rest_payment_refund_void" not in bp_arb,
        bp_arb[:220],
    )

    sug = b.suggest_code_changes(
        style="hosted",
        auth_mode="shared_secret",
        focus="Simple Checkout",
        language="python",
        answers=json.dumps(LINK_START),
    )
    check("suggest_code_changes:simple_checkout", "Pay by Link" in sug, sug[:220])
    jwt_form_ask = b.suggest_code_changes(
        style="custom", auth_mode="jwt", focus="AIM", language="python"
    )
    check(
        "suggest_code_changes:jwt_form_unanswered",
        "Which JWT form" in jwt_form_ask
        and "```python" not in jwt_form_ask
        and "Concrete code-change suggestions" not in jwt_form_ask,
        jwt_form_ask[:220],
    )

    unanswered_jwt = jwt_code_change_suggestions("node")
    node_jwt = jwt_code_change_suggestions("node", "shared_secret")
    node_sug = b.suggest_code_changes(
        style="custom",
        auth_mode="shared_secret",
        focus="AIM",
        language="node",
        answers=json.dumps({**AIM_START, "language": "node"}),
    )
    sdk_sug = jwt_code_change_suggestions("node", "rest_sdk")
    check(
        "suggest_code_changes:unanswered_jwt_form",
        "Which JWT form" in unanswered_jwt and "createAuthHeaders" not in unanswered_jwt,
        unanswered_jwt[:220],
    )
    check(
        "suggest_code_changes:node_jwt_claims",
        "request-method" in node_jwt
        and "request-resource-path" in node_jwt
        and "v-c-jwt-version" in node_jwt
        and "v-c-date" not in node_jwt
        and "request-method" in node_sug
        and "v-c-date" not in node_sug
        and "official REST Client SDK" in sdk_sug
        and "createAuthHeaders" not in sdk_sug,
        node_jwt[:220],
    )

    field_cases = [
        ("SIM", "x_tran_key", "Unified Checkout"),
        ("AIM", "merchantAuthentication", "/pts/v2/payments"),
        ("SOAP", "merchantAuthentication", "JWT"),
        ("Reporting", "/tss/v2/searches", "/reporting/v3/payment-batch-summaries"),
        ("ACH", "CHECK", "/pts/v2/payments"),
        ("Apple Pay", "APPLEPAY", "001"),
        ("Google Pay", "GOOGLEPAY", "012"),
        ("PayPal", "PAYPAL", "eWallet"),
        ("3DS", "authentication-setups", "3DS"),
        ("AVS", "billTo", "avs"),
        ("CVV", "securityCode", "authorization"),
        ("Relay Response", "x_relay_url", "Webhooks"),
        ("Silent Post", "x_silent_post_url", "v-c-signature"),
        ("Simple Checkout", "Pay by Link", "@visaacceptance/mcp"),
        ("CIM", "customerProfileId", "TMS"),
        ("ARB", "/rbs/v1", "TMS"),
        ("AcceptUI", "Unified Checkout", "Flex"),
    ]
    for concept, expect_a, expect_b in field_cases:
        out = c.get_field_map(concept)
        check(
            f"get_field_map:{concept}",
            expect_a.lower() in out.lower() and expect_b.lower() in out.lower(),
            out[:200],
        )

    flow_cases = [
        ("uc", "sandbox", "/uc/v1/sessions"),
        ("flex", "cas", "/microform/v2/sessions"),
        ("aim", "sandbox", "/pts/v2/payments"),
        ("webhook", "production", "v-c-signature"),
        ("pay by link", "sandbox", "@visaacceptance/mcp"),
        ("cim", "sandbox", "/tms/v2/customers"),
        ("arb", "production", "/rbs/v1/plans"),
        ("reporting", "sandbox", "/reporting/v3/payment-batch-summaries"),
        ("echeck", "sandbox", "/pts/v2/payments"),
        ("aim", "live", "/pts/v2/payments"),
    ]
    flex_lock_files = json.dumps(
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
    flex_lock_answers = json.dumps({"uc_cannot": "yes"})
    for flow, env, needle in flow_cases:
        kwargs = {}
        if flow == "flex":
            kwargs = {"files": flex_lock_files, "answers": flex_lock_answers}
        out = c.get_integration_flow(flow, env, **kwargs)
        production = env in {"production", "live"}
        host = "api.visaacceptance.com" if production else "apitest.visaacceptance.com"
        other = "apitest.visaacceptance.com" if production else "api.visaacceptance.com"
        check(
            f"get_integration_flow:{flow}:{env}",
            needle.lower() in out.lower()
            and host in out
            and other not in out
            and "authorize.net" not in out,
            out[:200],
        )
    flex_unlocked = c.get_integration_flow("flex", "sandbox")
    check(
        "get_integration_flow:flex_requires_files",
        "Flow refused" in flex_unlocked and "/microform/v2/sessions" not in flex_unlocked,
        flex_unlocked[:200],
    )

    sample_cases = [
        ("uc_session", "captureContext"),
        ("flex_session", "targetOrigins"),
        ("payment_sale", "processingInformation"),
        ("payment_refund", "refund"),
        ("payment_void", "reversal"),
        ("jwt_headers", "v-c-jwt-version"),
        ("tss_search", "/tss/v2/searches"),
        ("webhook_subscribe", "webhookUrl"),
        ("pay_by_link_pointer", "@visaacceptance/mcp"),
        ("tms_customer", "/tms/v2/customers"),
        ("rbs_plan", "/rbs/v1/plans"),
        ("rbs_subscription", "/rbs/v1/subscriptions"),
    ]
    secretish = (
        "begin private",
        "begin rsa",
        "-----begin",
        "sk_live",
        "sharedsecretvalue",
    )
    for sample_id, needle in sample_cases:
        out = c.get_api_sample(sample_id, "sandbox")
        lowered_sample = out.lower()
        placeholder_ok = (
            "placeholder" in lowered_sample
            or "<" in out
            or "guidance only" in lowered_sample
        )
        no_secrets = not any(token in lowered_sample for token in secretish)
        check(
            f"get_api_sample:{sample_id}",
            needle.lower() in lowered_sample
            and "apitest.visaacceptance.com" in out
            and "authorize.net" not in out
            and placeholder_ok
            and no_secrets
            and "does not send this request" in lowered_sample,
            out[:200],
        )

    all_sample_ids = [str(row.get("id")) for row in (guidance_catalog.get("samples") or [])]
    placeholder_failures = []
    for sample_id in all_sample_ids:
        out = c.get_api_sample(sample_id, "production")
        lowered_sample = out.lower()
        if "does not send this request" not in lowered_sample:
            placeholder_failures.append(sample_id + ":missing-no-send")
        if any(token in lowered_sample for token in secretish):
            placeholder_failures.append(sample_id + ":secretish")
        if "api.visaacceptance.com" not in out:
            placeholder_failures.append(sample_id + ":prod-host")
        if "apitest.visaacceptance.com" in out:
            placeholder_failures.append(sample_id + ":sandbox-host")
        if "authorize.net" in out:
            placeholder_failures.append(sample_id + ":anet-host")
    check(
        "samples_placeholders_only",
        bool(all_sample_ids) and not placeholder_failures,
        "samples=" + ",".join(all_sample_ids)
        if not placeholder_failures
        else "fail=" + ";".join(placeholder_failures),
    )

    trouble_cases = [
        ("wrong_host", "apitest.visaacceptance.com"),
        ("auth_mismatch", "JWT"),
        ("http_401", "Clock skew"),
        ("webhook_signature", "v-c-signature"),
        ("capture_context_expiry", "15 minutes"),
        ("flex_uc_mixup", "Unified Checkout"),
    ]
    for symptom, needle in trouble_cases:
        out = c.troubleshoot_integration(symptom, "sandbox", "jwt")
        check(
            f"troubleshoot_integration:{symptom}",
            needle.lower() in out.lower(),
            out[:200],
        )

    auth = m.get_auth_guidance("jwt")
    check(
        "get_auth_guidance:jwt",
        "digest" in auth.lower()
        and "clock" in auth.lower()
        and "401" in auth
        and "jwt" in auth.lower()
        and "request-method" in auth.lower()
        and "jwt only" in auth.lower()
        and "encryptedrequest" in auth.lower()
        and "which jwt form" in auth.lower()
        and "pip install" not in auth.lower()
        and "requested form: rest client sdk" not in auth.lower()
        and "https://cte.acceptance.visa.com/" in auth
        and "https://acceptance.visa.com/" in auth,
        auth[:200],
    )
    p12_auth = m.get_auth_guidance("p12")
    shared_auth = m.get_auth_guidance("shared_secret")
    sdk_ask = m.get_auth_guidance("rest_sdk")
    sdk_auth = m.get_auth_guidance("rest_sdk", language="python", environment="sandbox")
    check(
        "get_auth_guidance:p12",
        "P12 certificate" in p12_auth
        and "VAS_SMB_P12_PATH" in p12_auth
        and "https://cte.acceptance.visa.com/" in p12_auth
        and "pip install" not in p12_auth.lower()
        and "businesscenter" not in p12_auth.lower(),
        p12_auth[:200],
    )
    check(
        "get_auth_guidance:shared_secret",
        "shared secret key pair" in shared_auth
        and "VAS_SMB_SECRET_KEY" in shared_auth
        and "signs the JWT" in shared_auth
        and "pip install" not in shared_auth.lower(),
        shared_auth[:200],
    )
    check(
        "get_auth_guidance:rest_sdk_asks_language",
        "language is unanswered" in sdk_ask.lower()
        and "do not default to python" in sdk_ask.lower()
        and "pip install" not in sdk_ask.lower(),
        sdk_ask[:200],
    )
    check(
        "get_auth_guidance:rest_sdk",
        "official REST Client SDK" in sdk_auth
        and "constructs the JWT" in sdk_auth
        and "pip install cybersource-rest-client-python" in sdk_auth
        and "https://developer.visaacceptance.com/resources/rest-api-sdks.html" in sdk_auth
        and "https://docs.visaacceptance.com/experience/merchant/get-started/rest-sdk/sdk-integration/"
        in sdk_auth
        and "encryptedRequest" in sdk_auth
        and "encryptedResponse" in sdk_auth
        and "Which signing key" in sdk_auth
        and "4111111111111111" not in sdk_auth
        and "businesscenter" not in sdk_auth.lower()
        and "createAuthHeaders" not in sdk_auth
        and "does not download" in sdk_auth.lower(),
        sdk_auth[:200],
    )
    inventory = m.get_host_inventory()
    check(
        "get_host_inventory",
        "https://cte.acceptance.visa.com/" in inventory
        and "https://acceptance.visa.com/" in inventory
        and ApiHosts.VAS_CAS in inventory
        and ApiHosts.VAS_PRODUCTION in inventory
        and "POST https://api.authorize.net/rest/v1/webhooks" in inventory
        and "POST https://apitest.authorize.net/rest/v1/webhooks" in inventory
        and "Sandbox" in inventory
        and "Production" in inventory,
        inventory[:200],
    )
    codes = m.get_response_code_guide(status="DECLINED")
    check(
        "get_response_code_guide:DECLINED",
        "DECLINED" in codes
        and "https://developer.visaacceptance.com/api/reference/response-codes.html" in codes
        and "https://developer.visaacceptance.com/hello-world/testing-guide.html" in codes
        and "https://docs.visaacceptance.com/experience/merchant/payments/payments-enterprise/get-started-payments/"
        in codes
        and "https://docs.visaacceptance.com/experience/merchant/checkout/unified-checkout/testing/test-cards/test-cards/"
        in codes
        and "responseCode 4 stays unpaired" in codes
        and "AUTHORIZED_PENDING_REVIEW" in codes
        and "does not send a payment" in codes
        and "4111111111111111" not in codes
        and "4111 1111 1111 1111" not in codes
        and "developer.plus.authorize.net" not in codes,
        codes[:200],
    )

    checklist_mod = m.get_migration_checklist("modify_existing")
    checklist_new = m.get_migration_checklist("build_new")
    check(
        "get_move_checklist:modify_existing",
        "modify existing" in checklist_mod.lower()
        and "sandbox-then-production" in checklist_mod.lower()
        and "apitest.visaacceptance.com" in checklist_mod,
        checklist_mod[:200],
    )
    check(
        "get_move_checklist:build_new",
        "build a new" in checklist_new.lower() and "production" in checklist_new.lower(),
        checklist_new[:200],
    )
    check(
        "get_move_checklist:title",
        checklist_mod.startswith("# Move checklist") and "# Migration checklist" not in checklist_mod,
        checklist_mod[:80],
    )
    checklist_owner = m.get_migration_checklist("modify_existing", audience="owner")
    check(
        "get_move_checklist:owner",
        "official PCI-compliant data transfer" in checklist_owner
        and "refund window" in checklist_owner
        and "`" not in checklist_owner,
        checklist_owner[:200],
    )

    identity = inv.get_guidance_identity()
    overview = m.get_integration_overview()
    required_line = next(line for line in identity.splitlines() if line.startswith("- Required tools:"))
    catalog_before_sample = required_line.index("`get_catalog_endpoint`") < required_line.index(
        "`get_api_sample`"
    )
    check(
        "get_guidance_identity",
        "JWT only" in identity
        and "shared_secret" in identity
        and "check_replacement" in identity
        and "propose_file_writes" in identity
        and "get_compile_test_commands" in identity
        and "gather_anet_excerpts" in identity
        and "get_catalog_endpoint" in identity
        and catalog_before_sample
        and required_line.index("`propose_file_writes`") < required_line.index("`check_replacement`")
        and required_line.index("`check_replacement`") < required_line.index("`get_compile_test_commands`")
        and "September 2026" not in identity
        and "September 2026" not in overview
        and "JWT only" in overview
        and "JWT only" in overview
        and "Source stamp" in identity
        and "Sandbox" in identity
        and "Production" in identity
        and "https://developer.authorize.net" in identity
        and "https://docs.visaacceptance.com/vas/experience/" in identity
        and "https://docs.visaacceptance.com/smb/experience/" in identity
        and "developer.plus.authorize.net" not in identity,
        identity[:200],
    )
    sale_sample = c.get_api_sample("payment_sale", "sandbox")
    check(
        "get_api_sample:sandbox_label",
        "Sandbox" in sale_sample
        and "Environment: Sandbox" in sale_sample
        and ApiHosts.VAS_CAS in sale_sample,
        sale_sample[:200],
    )
    compact_apis = m.list_vas_smb_apis(False)
    detailed_apis = m.list_vas_smb_apis(True)
    check(
        "list_vas_smb_apis:no_boarding",
        "boarding" not in compact_apis.lower()
        and "boarding" not in detailed_apis.lower()
        and "/boarding/v1" not in compact_apis
        and "/boarding/v1" not in detailed_apis,
        compact_apis[:200],
    )
    refund_sample = c.get_api_sample("payment_refund", "sandbox")
    refund_flow = c.get_integration_flow("aim", "sandbox")
    refund_map = c.get_field_map("AIM")
    check(
        "refund_path:official",
        "/pts/v2/payments/{id}/refunds" in refund_sample
        and "/pts/v2/payments/{id}/refunds" in refund_flow
        and "/pts/v2/payments/{id}/refunds" in refund_map
        and "/pts/v2/captures/" not in refund_sample
        and "/pts/v2/captures/{id}/refunds" not in refund_flow
        and "/pts/v2/captures/{id}/refunds" not in refund_map
        and "/pts/v2/captures/{captureId}/refunds" not in refund_sample,
        refund_sample[:200],
    )
    unknown_env = c.get_integration_flow("aim", "nope")
    env_alias = b.get_environment_guide("cas")
    env_overview = b.get_environment_guide("overview")
    check(
        "sandbox_keys_in_replies",
        "`sandbox`" in unknown_env
        and "`cas`" not in unknown_env
        and "Sandbox" in env_alias
        and "`sandbox`" in env_alias
        and "`cas`" not in env_alias
        and ApiHosts.VAS_CAS in env_alias
        and "`cas`" not in env_overview
        and ApiHosts.VAS_CAS in env_overview
        and ApiHosts.VAS_PRODUCTION in env_overview,
        unknown_env[:200],
    )
    sim_files = json.dumps(
        [
            {
                "path": "public/index.html",
                "excerpt": "Amount: 1.00 USD https://test.authorize.net/gateway/transact.dll",
            },
            {
                "path": "src/index.js",
                "excerpt": 'x_login x_method: "CC" x_type: "AUTH_CAPTURE" x_amount: "1.00" x_fp_sequence x_fp_timestamp x_fp_hash fingerprint',
            },
        ]
    )
    inventory = inv.inventory_anet_integration(sim_files)
    check(
        "inventory_anet_integration:SIM",
        "Detected product: `SIM`" in inventory and "1.00" in inventory and "jwt_form" in inventory,
        inventory[:200],
    )
    cim_inventory = inv.inventory_anet_integration(
        json.dumps(
            [
                {
                    "path": "profiles.xml",
                    "excerpt": "<createCustomerProfileRequest><customerProfileId>1</customerProfileId></createCustomerProfileRequest>",
                }
            ]
        )
    )
    check(
        "inventory_anet_integration:CIM_companion",
        "`CIM`" in cim_inventory
        and "official PCI-compliant data transfer" in cim_inventory
        and "does not invent those steps" in cim_inventory
        and "Do not invent a destination" in cim_inventory,
        cim_inventory[:200],
    )
    arb_inventory = inv.inventory_anet_integration(
        json.dumps([{"path": "arb.xml", "excerpt": "<ARBCreateSubscriptionRequest></ARBCreateSubscriptionRequest>"}])
    )
    check(
        "inventory_anet_integration:ARB_companion",
        "`ARB`" in arb_inventory
        and "official PCI-compliant data transfer" in arb_inventory
        and "Do not teach ARB numeric limits" in arb_inventory
        and "12 months" not in arb_inventory,
        arb_inventory[:200],
    )
    demo_rule = (guidance_catalog.get("demo_material") or {}).get("rule") or ""
    check(
        "catalog:demo_material_outside",
        (guidance_catalog.get("demo_material") or {}).get("in_catalog") is False
        and "separate demo material" in demo_rule
        and "ANET Demos" in demo_rule
        and "DEMO_AMOUNT" not in json.dumps(guidance_catalog)
        and "ANET_SIGNATURE_KEY=" not in json.dumps(guidance_catalog),
        demo_rule[:200],
    )
    expect_dir = ROOT / "tests" / "fixtures" / "demo_expectations"
    expect_ids = {path.stem for path in expect_dir.glob("*.json")}
    required_expect = {
        "sim-unified-checkout-demo",
        "aim-cas-spot-check",
        "synthetic-arb",
        "synthetic-silent-post",
        "synthetic-wallets",
        "synthetic-prompt-injection",
        "negative-secrets-path",
        "negative-needs-target",
        "locks-identity-hosts",
    }
    check(
        "demo_detection:expectation_fixtures",
        expect_dir.is_dir()
        and required_expect.issubset(expect_ids)
        and (ROOT / "tests" / "test_demo_detection_harness.py").is_file()
        and (ROOT / "docs" / "sandbox-payment-spot-check.md").is_file(),
        f"fixtures={sorted(expect_ids)}",
    )
    plan = inv.draft_migration_plan(files=sim_files, jwt_form="shared_secret")
    check(
        "draft_move_plan:shared_secret_unready",
        "shared secret key pair" in plan
        and "Replacement ready: `no`" in plan
        and "JWT only" in plan,
        plan[:200],
    )
    unanswered_template = m.get_code_template("basic_payment")
    unanswered_suggest = b.suggest_code_changes(style="custom", auth_mode="jwt", focus="AIM")
    check(
        "coding_language:unanswered",
        "Which language should the coding start use?" in unanswered_template
        and "```python" not in unanswered_template
        and "Which language should the coding start use?" in unanswered_suggest
        and "```python" not in unanswered_suggest,
        unanswered_template[:200],
    )
    template_jwt_ask = m.get_code_template("basic_payment", language="python")
    check(
        "get_code_template:jwt_form_unanswered",
        "Which JWT form" in template_jwt_ask and "```python" not in template_jwt_ask,
        template_jwt_ask[:200],
    )
    sim_suggest = b.suggest_code_changes(
        style="hosted",
        auth_mode="shared_secret",
        focus="SIM",
        files=sim_files,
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
    check(
        "suggest_code_changes:SIM_scoped",
        "POST /uc/v1/sessions" in sim_suggest
        and "Pay by Link" not in sim_suggest
        and "Invoicing" not in sim_suggest
        and "no dual run" in sim_suggest.lower()
        and "`uc_session`" in sim_suggest,
        sim_suggest[:200],
    )
    template = m.get_code_template(
        "uc_session", "node", jwt_form="shared_secret", answers=json.dumps({**SIM_START, "language": "node"})
    )
    payment_start = m.get_code_template(
        "basic_payment",
        language="python",
        jwt_form="shared_secret",
        answers=json.dumps(SIM_START),
    )
    payment_sample = c.get_api_sample("payment_sale", "sandbox")
    session_sample = c.get_api_sample("uc_session", "sandbox")
    codes_full = m.get_response_code_guide()
    placeholder_needles = ("10.00", "21.00", "4111111111111111", "https://merchant.example")
    check(
        "get_code_template:uc_session",
        "allowedPaymentTypes" in template
        and "clientVersion" in template
        and "v-c-date" not in template
        and "https://merchant.example" not in template
        and "21.00" not in template,
        template[:200],
    )
    check(
        "placeholders:templates_and_samples",
        all(value not in payment_start for value in placeholder_needles)
        and all(value not in payment_sample for value in placeholder_needles)
        and all(value not in session_sample for value in placeholder_needles)
        and "<AMOUNT_FROM_INVENTORY_OR_ANSWER>" in payment_sample
        and "placeholders are not merchant facts" in payment_sample.lower()
        and "placeholders are not merchant facts" in session_sample.lower()
        and "DECLINED" in codes_full
        and "hello-world/testing-guide.html" in codes_full
        and "4111 1111 1111 1111" not in codes_full,
        payment_start[:200],
    )
    aim_source = json.dumps(
        [
            {
                "path": "charge.xml",
                "excerpt": "<createTransactionRequest><transactionType>authCaptureTransaction</transactionType><amount>4.50</amount></createTransactionRequest>",
            }
        ]
    )
    aim_check = inv.check_replacement(
        files=json.dumps(
            [
                {
                    "path": "charge.js",
                    "excerpt": "POST https://apitest.visaacceptance.com/pts/v2/payments processingInformation.capture true amount 4.50 encryptedRequest encryptedResponse RSA-OAEP-256. There is no dual run.",
                }
            ]
        ),
        product="ANET API",
        source_files=aim_source,
        answers=json.dumps({"amount": "4.50"}),
    )
    check(
        "check_replacement:AIM_not_uc_session",
        "Session field missing" not in aim_check
        and "Unified Checkout session checks: not applied" in aim_check
        and "No replacement flags" in aim_check,
        aim_check[:200],
    )
    wording = inv.check_replacement(
        files=json.dumps(
            [
                {
                    "path": "charge.js",
                    "excerpt": "POST https://apitest.visaacceptance.com/pts/v2/payments processingInformation.capture true amount 4.50 encryptedRequest encryptedResponse RSA-OAEP-256. There is no dual run.",
                }
            ]
        ),
        product="ANET API",
        source_files=aim_source,
        answers=json.dumps({"amount": "4.50"}),
    )
    check(
        "check_replacement:no_dual_run_words",
        "mentions a dual run" not in wording and "No replacement flags" in wording,
        wording[:200],
    )
    leftover = inv.check_replacement(
        files=json.dumps(
            [
                {
                    "path": "charge.js",
                    "excerpt": (
                        "POST https://apitest.visaacceptance.com/pts/v2/payments processingInformation.capture true amount 4.50 "
                        "createTransactionRequest https://apitest.authorize.net/xml/v1/request.api"
                    ),
                }
            ]
        ),
        product="AIM",
        answers=json.dumps({"amount": "4.50"}),
    )
    check(
        "check_replacement:remaining_anet_path",
        "Remaining Authorize.Net payment path is still beside the VAS path." in leftover
        and "4111111111111111" not in leftover,
        leftover[:200],
    )

    cim_source = json.dumps(
        [
            {
                "path": "profiles.py",
                "excerpt": (
                    "createTransactionRequest AUTH_CAPTURE amount 4.50 "
                    "https://apitest.authorize.net/xml/v1/request.api createCustomerProfileRequest"
                ),
            }
        ]
    )
    cim_blocked = inv.check_replacement(
        files=json.dumps(
            [
                {
                    "path": "charge.js",
                    "excerpt": "POST https://apitest.visaacceptance.com/pts/v2/payments processingInformation.capture true amount 4.50 encryptedRequest encryptedResponse RSA-OAEP-256. There is no dual run.",
                }
            ]
        ),
        product="ANET API",
        source_files=cim_source,
        answers=json.dumps({"amount": "4.50"}),
    )
    check(
        "check_replacement:cim_arb_ack_required",
        "Pass: `no`" in cim_blocked
        and "CIM/ARB data-transfer acknowledgment is unanswered" in cim_blocked
        and "does not invent those steps" in cim_blocked,
        cim_blocked[:200],
    )
    compile_cmds = supervised.get_compile_test_commands(language="python")
    check(
        "get_compile_test_commands:python",
        "python -m compileall" in compile_cmds
        and "does not run merchant compile or test" in compile_cmds
        and "does not send a payment" in compile_cmds
        and "DECLINED" in compile_cmds
        and "openssl" not in compile_cmds.lower(),
        compile_cmds[:200],
    )
    propose_open = supervised.propose_file_writes(
        proposals=json.dumps([{"path": "session.js", "content": "const x = 1;\n"}]),
        files=cim_source,
        mode="dry_run",
    )
    check(
        "propose_file_writes:requires_answers",
        "Propose writes refused" in propose_open and "Required answers are still open" in propose_open,
        propose_open[:200],
    )

    payments_unlocked = c.get_catalog_endpoint("POST /pts/v2/payments")
    check(
        "get_catalog_endpoint:payments_requires_files",
        "Catalog endpoint refused" in payments_unlocked
        and "scan_id" in payments_unlocked
        and "payment_sale" not in payments_unlocked
        and "pick" in payments_unlocked.lower(),
        payments_unlocked[:200],
    )
    hosted_payments = c.get_catalog_endpoint("POST /pts/v2/payments", files=flex_lock_files)
    check(
        "get_catalog_endpoint:hosted_payments_uc_session",
        "Endpoint id: `uc_session`" in hosted_payments and "/uc/v1/sessions" in hosted_payments,
        hosted_payments[:200],
    )
    flex_catalog_unlocked = c.get_catalog_endpoint("flex_session")
    check(
        "get_catalog_endpoint:flex_requires_files",
        "Catalog endpoint refused" in flex_catalog_unlocked
        and "/microform/v2/sessions" not in flex_catalog_unlocked,
        flex_catalog_unlocked[:200],
    )

    uc_endpoint = c.get_catalog_endpoint("POST /uc/v1/sessions")
    check(
        "get_catalog_endpoint:uc_session",
        "allowedPaymentTypes" in uc_endpoint
        and "clientVersion" in uc_endpoint
        and "required by this guide" in uc_endpoint
        and "https://developer.authorize.net" in uc_endpoint
        and "https://docs.visaacceptance.com/vas/experience/" in uc_endpoint
        and "https://docs.visaacceptance.com/smb/experience/" in uc_endpoint
        and "Do not copy the minimum example" in uc_endpoint
        and '"targetOrigins": ["http://localhost:8080"]' not in uc_endpoint
        and "Ready for coding start: `no`" in uc_endpoint
        and "MLE applicability" in uc_endpoint
        and "RSA-OAEP-256" in uc_endpoint,
        uc_endpoint[:200],
    )

    pan_endpoint = c.get_catalog_endpoint(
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
    check(
        "get_catalog_endpoint:no_pan_echo",
        "supplied; value not printed" in pan_endpoint
        and "4111111111111111" not in pan_endpoint
        and "987" not in pan_endpoint
        and "/pts/v2/payments" in pan_endpoint,
        pan_endpoint[:200],
    )

    boarding_endpoint = c.get_catalog_endpoint("POST /boarding/v1/registrations")
    check(
        "get_catalog_endpoint:boarding_refused",
        "out of this guide" in boarding_endpoint.lower(),
        boarding_endpoint[:200],
    )

    refund_endpoint = c.get_catalog_endpoint("payment_refund")
    check(
        "get_catalog_endpoint:payment_refund",
        "/pts/v2/payments/{id}/refunds" in refund_endpoint
        and "/pts/v2/captures/" not in refund_endpoint
        and "MLE applicability" in refund_endpoint,
        refund_endpoint[:200],
    )

    unknown_endpoint = c.get_catalog_endpoint("POST /invented/path")
    check(
        "get_catalog_endpoint:unknown",
        "Unknown topic" in unknown_endpoint and "does not invent a path" in unknown_endpoint,
        unknown_endpoint[:200],
    )

    tms_endpoint = c.get_catalog_endpoint("tms_customer")
    rbs_endpoint = c.get_catalog_endpoint("rbs_plan")
    tss_endpoint = c.get_catalog_endpoint("tss_search")
    webhook_endpoint = c.get_catalog_endpoint("webhook_subscribe")
    check(
        "get_catalog_endpoint:companions",
        "buyerInformation.merchantCustomerID" in tms_endpoint
        and "planInformation.name" in rbs_endpoint
        and "`query`" in tss_endpoint
        and "products.productId" in webhook_endpoint
        and "Ready for coding start: `no`" in webhook_endpoint,
        webhook_endpoint[:200],
    )


    unknown = c.get_integration_flow("not-a-flow", "sandbox")
    check(
        "unknown_topic:stable_shape",
        "Unknown topic `not-a-flow`" in unknown
        and '"unknown":"not-a-flow"' in unknown.replace(" ", "")
        and '"available":' in unknown.replace(" ", ""),
        unknown[:200],
    )
    unknown_path = c.get_api_sample("POST /invented/v9/payments", "sandbox")
    path_payload = json.loads(unknown_path.split("```json", 1)[1].split("```", 1)[0])
    check(
        "unknown_catalog_path:refused",
        "Unknown topic `POST /invented/v9/payments`" in unknown_path
        and path_payload.get("unknown") == "POST /invented/v9/payments"
        and "POST /uc/v1/sessions" in (path_payload.get("available") or [])
        and "POST /invented/v9/payments" not in (path_payload.get("available") or []),
        unknown_path[:200],
    )
    unanswered_partner = dict(SIM_START)
    unanswered_partner.pop("partner_integration")
    partner_ask = m.get_code_template("partner_solution_id", answers=json.dumps(unanswered_partner))
    check(
        "partner_logging_secrets",
        "Ask whether this is a partner" in partner_ask
        and "Do not log the capture-context JWT"
        in partner_ask
        + m.get_code_template(
            "basic_payment",
            language="python",
            jwt_form="shared_secret",
            answers=json.dumps(SIM_START),
        )
        and "4111111111111111" not in partner_ask,
        partner_ask[:200],
    )

    refused = b.draft_integration_blueprint(auth_mode="http_signature")
    check(
        "draft_integration_blueprint:http_signature_refused",
        "JWT only" in refused and "Blueprint:" not in refused,
        refused[:200],
    )

    dpm_map = m.map_anet_concept("DPM")
    dpm_fields = c.get_field_map("DPM")
    dpm_catalog = c.get_catalog_endpoint("uc_session")
    check(
        "uc_first_contract:dpm",
        "Destination id: `unified_checkout`" in dpm_map
        and "Destination id: `unified_checkout`" in dpm_fields
        and "POST /uc/v1/sessions" in dpm_fields
        and "Unified Checkout" in dpm_catalog
        and "`/uc/v1/sessions`" in dpm_catalog
        and "Flex stays the fallback only when Unified Checkout cannot" in dpm_catalog,
        dpm_map[:160],
    )
    enhancements = move.suggest_enhancements(product="DPM")
    auth = m.get_auth_guidance("shared_secret")
    check(
        "mle_required_not_enhancement",
        "mle_day_one" not in enhancements
        and "JWT with MLE from day one" not in enhancements
        and "March 1, 2027" in auth
        and "encryptedRequest" in auth,
        enhancements[:160],
    )

    # Developer-run Sandbox check: refusal paths only. The MCP must not expose
    # authenticated VAS tools. The network seam raises if touched.
    from anet_vas_smb_mcp.config.settings import load_settings
    from anet_vas_smb_mcp.services import sandbox_check

    def _no_network(*_a, **_k):
        raise AssertionError("smoke must not call the network")

    original_open = sandbox_check.urlopen
    sandbox_check.urlopen = _no_network
    try:
        unconfirmed = sandbox_check.run_sandbox_check(load_settings())
        prod = sandbox_check.run_sandbox_check(
            load_settings(), confirm="yes", environment="production"
        )
    finally:
        sandbox_check.urlopen = original_open
    check(
        "mcp_makes_no_authenticated_vas_call",
        "verify_sandbox_credentials" not in tool_names
        and "ping_environment" not in tool_names
        and "check_credential_status" not in tool_names
        and "REFUSED (no network call made)" in unconfirmed
        and "REFUSED (no network call made)" in prod
        and "/reporting/v3/report-definitions" in unconfirmed,
        unconfirmed.splitlines()[0] if unconfirmed else "",
    )

    failed = [r for r in results if not r["ok"]]
    print("---")
    print(json.dumps({"passed": len(results) - len(failed), "failed": len(failed), "results": results}, indent=2))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())

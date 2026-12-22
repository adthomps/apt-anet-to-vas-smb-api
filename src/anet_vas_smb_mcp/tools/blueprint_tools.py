"""Blueprint / guide / code-change suggestion handlers (guidance MCP core)."""

from __future__ import annotations

import json
from typing import Any

from anet_vas_smb_mcp.prompts import errors, guidance
from anet_vas_smb_mcp.prompts.security import LOGGING_RULE
from anet_vas_smb_mcp.services.jwt_auth import (
    describe_jwt_plan,
    jwt_code_change_suggestions,
    jwt_form_unanswered_reply,
    normalize_jwt_form,
    official_sdk_resources,
    parse_auth_answers,
)
from anet_vas_smb_mcp.tools.inventory_tools import (
    JWT_FORMS,
    http_signature_refusal,
    is_http_signature,
    replacement_constraint_lines,
    resolve_coding_language,
)
from anet_vas_smb_mcp.utils.catalog import load_api_catalog
from anet_vas_smb_mcp.utils.constants import ApiHosts, PortalUrls
from anet_vas_smb_mcp.utils.redact import mask_text


class BlueprintToolHandler:
    def list_blueprints(self) -> str:
        catalog = load_api_catalog()
        items = [
            {
                "id": b.get("id"),
                "title": b.get("title"),
                "style": b.get("style"),
                "goal": b.get("goal"),
            }
            for b in catalog.get("blueprints", [])
        ]
        return json.dumps(items, separators=(",", ":"))

    def get_environment_guide(self, environment: str = "overview") -> str:
        catalog = load_api_catalog()
        envs: list[dict[str, Any]] = catalog.get("environments", [])
        key = environment.strip().lower()
        anet_envs: list[dict[str, Any]] = catalog.get("anet_environments", [])
        hosts = catalog.get("hosts") or {}
        anet_hosts = hosts.get("anet") or {}
        vas_hosts = hosts.get("vas") or {}
        if key in {"overview", "all", ""}:
            blocks = [
                "# Environments: ANET XML hosts and VAS SMB hosts",
                "",
                guidance.ENVIRONMENT_GUIDE,
                "",
                "## Canonical hosts",
                "",
                f"- ANET production: `{anet_hosts.get('production') or ApiHosts.ANET_PRODUCTION}`",
                f"- ANET sandbox: `{anet_hosts.get('sandbox') or ApiHosts.ANET_SANDBOX}`",
                f"- VAS Sandbox: `{vas_hosts.get('sandbox') or ApiHosts.VAS_CAS}`",
                f"- VAS Production: `{vas_hosts.get('production') or ApiHosts.VAS_PRODUCTION}`",
                f"- VAS SMB Sandbox portal: `{(hosts.get('portals') or {}).get('vas_smb_sandbox') or PortalUrls.SANDBOX}`",
                f"- VAS SMB Production portal: `{(hosts.get('portals') or {}).get('vas_smb_production') or PortalUrls.PRODUCTION}`",
                "",
                f"The hostname prefix `apitest` is shared. Authorize.Net Sandbox is `apitest.authorize.net`. VAS Sandbox is `{ApiHosts.VAS_CAS_HOSTNAME}`. Call the environments Sandbox and Production.",
                "",
            ]
            for env in anet_envs:
                blocks.extend(_render_environment_block(env))
            for env in envs:
                blocks.extend(_render_environment_block(env))
            return "\n".join(blocks).strip()

        if key in {"apitest", "apitest host", "apitest hostname"}:
            return (
                "# Shared alias: apitest\n\n"
                "`apitest` is a hostname prefix used by both systems. It does not name one API host by itself.\n\n"
                f"- ANET sandbox: `{ApiHosts.ANET_SANDBOX}`\n"
                f"- VAS Sandbox: `{ApiHosts.VAS_CAS}`\n"
                f"- ANET production stays `{ApiHosts.ANET_PRODUCTION}`\n"
                f"- VAS production stays `{ApiHosts.VAS_PRODUCTION}`\n\n"
                "Use `anet_sandbox` or `anet_production` for Authorize.Net XML hosts. "
                "Use `sandbox` or `production` for VAS REST hosts."
            )

        match = _find_environment(envs + anet_envs, key)
        if not match:
            available = [str(e.get("id")) for e in envs + anet_envs] + [
                "overview",
                "apitest",
            ]
            return errors.unknown_topic(environment, available)
        extra = ""
        if match.get("env_var"):
            extra = f"- Env var: `{match.get('env_var')}`\n"
        return (
            f"# {match.get('label')}\n\n"
            f"- id: `{match.get('id')}`\n"
            f"- System: `{match.get('system')}`\n"
            f"- Host example: `{match.get('host_example')}`\n"
            f"{extra}"
            f"- Notes: {match.get('notes')}\n"
        )

    def get_integration_style_guide(self, style: str = "overview") -> str:
        catalog = load_api_catalog()
        styles: list[dict[str, Any]] = catalog.get("integration_styles", [])
        key = style.strip().lower()
        if key in {"overview", "all", ""}:
            blocks = ["# Hosted vs custom integrations", "", guidance.STYLE_GUIDE, ""]
            for item in styles:
                blocks.append(f"## {item.get('label')} (`{item.get('id')}`)")
                blocks.append(f"- Summary: {item.get('summary')}")
                examples = item.get("examples") or []
                if examples:
                    blocks.append(f"- Examples: {', '.join(examples)}")
                apis = item.get("primary_apis") or []
                if apis:
                    blocks.append(f"- Primary APIs: {', '.join(f'`{a}`' for a in apis)}")
                blocks.append("")
            return "\n".join(blocks).strip()

        match = next((s for s in styles if s.get("id") == key), None)
        if not match:
            available = [str(s.get("id")) for s in styles] + ["overview"]
            return errors.unknown_topic(style, available)
        examples = ", ".join(match.get("examples") or [])
        apis = ", ".join(f"`{a}`" for a in (match.get("primary_apis") or []))
        return (
            f"# {match.get('label')}\n\n"
            f"- Summary: {match.get('summary')}\n"
            f"- Examples: {examples}\n"
            f"- Primary APIs: {apis}\n"
        )

    def draft_integration_blueprint(
        self,
        style: str = "custom",
        environment: str = "sandbox",
        auth_mode: str = "jwt",
        focus: str = "payments",
        blueprint_id: str = "",
        path_mode: str = "modify_existing",
        answers: str = "",
    ) -> str:
        """Compose a markdown blueprint for modifying or building an integration."""
        catalog = load_api_catalog()
        answer_map: dict[str, Any] = {}
        if str(answers or "").strip():
            try:
                parsed_answers = json.loads(answers)
            except json.JSONDecodeError:
                return "Could not parse `answers` as JSON. Pass an object of question ids to answers."
            if not isinstance(parsed_answers, dict):
                return "Pass `answers` as a JSON object."
            answer_map = {str(key): parsed_answers[key] for key in parsed_answers}
        answered_form = str(answer_map.get("jwt_form") or "").strip()
        if answered_form and (not auth_mode.strip() or auth_mode.strip().lower() in {"jwt", "overview"}):
            auth_mode = answered_form
        answered_env = str(answer_map.get("environment") or "").strip()
        if answered_env and (not environment.strip() or environment.strip().lower() == "sandbox"):
            environment = answered_env
        answered_language = str(answer_map.get("language") or "").strip()
        answered_partner = str(answer_map.get("partner_integration") or "").strip()
        style_key = style.strip().lower() or "custom"
        env_key = environment.strip().lower() or "sandbox"
        auth_key = auth_mode.strip().lower() or "jwt"
        focus_key = focus.strip().lower() or "payments"
        path_key = path_mode.strip().lower() or "modify_existing"
        if is_http_signature(auth_key) or is_http_signature(str(answer_map.get("jwt_form") or "")):
            return http_signature_refusal()
        if path_key in {"modify", "existing", "migrate"}:
            path_key = "modify_existing"
        if path_key in {"new", "greenfield", "build"}:
            path_key = "build_new"
        if path_key not in {"modify_existing", "build_new"}:
            return errors.unknown_topic(path_mode, ["modify_existing", "build_new"])

        if style_key not in {"hosted", "custom"}:
            return errors.unknown_topic(style, ["hosted", "custom"])
        jwt_aliases = {
            "jwt",
            "p12",
            "certificate",
            "shared_secret",
            "shared secret",
            "rest_sdk",
            "rest client sdk",
            "sdk",
            "both",
            "overview",
            "",
        }
        if auth_key not in jwt_aliases:
            return errors.unknown_topic(
                auth_mode, ["jwt", "p12", "shared_secret", "rest_sdk"]
            )
        form_key = normalize_jwt_form(auth_key)
        form_label = JWT_FORMS.get(form_key, "")
        auth_display = form_key if form_label else "jwt"

        env = _find_environment(catalog.get("environments", []), env_key)
        if env is None:
            return errors.unknown_topic(
                environment,
                [str(e.get("id")) for e in catalog.get("environments", [])],
            )

        blueprint = None
        if blueprint_id.strip():
            blueprint = next(
                (b for b in catalog.get("blueprints", []) if b.get("id") == blueprint_id.strip()),
                None,
            )
            if blueprint is None:
                return errors.unknown_topic(
                    blueprint_id,
                    [str(b.get("id")) for b in catalog.get("blueprints", [])],
                )
        else:
            blueprint = _pick_blueprint(catalog.get("blueprints", []), style_key, focus_key)

        mappings = [
            m
            for m in catalog.get("anet_to_vas_mappings", [])
            if style_key in (m.get("styles") or ["hosted", "custom"])
        ]
        if focus_key and focus_key not in {"payments", "all"}:
            mappings = [
                m
                for m in mappings
                if focus_key in m.get("anet", "").lower()
                or focus_key in m.get("vas", "").lower()
                or focus_key in m.get("notes", "").lower()
            ] or mappings

        title = (blueprint or {}).get("title") or f"{style_key} {focus_key} integration"
        goal = (blueprint or {}).get("goal") or "Draft ANET → VAS SMB integration changes"
        bp_id = (blueprint or {}).get("id") or "ad_hoc"

        lines = [
            f"# Blueprint: {title}",
            "",
            f"- Blueprint id: `{bp_id}`",
            f"- Style: `{style_key}`",
            f"- Environment: `{env.get('id')}` — `{env.get('host_example')}`",
            f"- Auth mode: `{auth_display}`",
            (
                f"- JWT form: {form_label}"
                if form_label
                else "- JWT form: unanswered. `jwt` means JWT only. It does not choose P12, shared secret, or REST Client SDK."
            ),
            f"- Focus: `{focus_key}`",
            f"- Path: `{path_key}`",
            (
                f"- Language: `{answered_language}`"
                if answered_language
                else "- Language: unanswered. Do not assume Python."
            ),
            (
                f"- Partner integration: `{answered_partner}`"
                if answered_partner
                else "- Partner integration: unanswered. Do not add a solutionId from a usual partner option."
            ),
            f"- Goal: {goal}",
            "",
            "## Product intent",
            "",
            guidance.PRODUCT_INTENT,
            "",
            "## Required MCP sequence",
            "",
            "1. `map_anet_concept` / `get_product_mapping_table`",
            "2. `get_field_map`",
            "3. `get_integration_flow`",
            "4. `get_auth_guidance` + `get_api_sample`",
            "5. this blueprint, then `suggest_code_changes`",
            "6. `get_move_checklist` before production",
            "",
            "## What to change (high level)",
            "",
        ]

        if path_key == "modify_existing":
            lines.extend(
                [
                    "Modify-existing: inventory current ANET products and replace adapters. Store VAS ids. There is no dual run. Existing CIM profiles and ARB subscriptions need the official PCI-compliant data transfer.",
                    "",
                ]
            )
        else:
            lines.extend(
                [
                    "Build-new: start on Sandbox with one JWT client and the locked destination flow, then cut over Sandbox → Production.",
                    "",
                ]
            )

        if style_key == "hosted":
            lines.extend(
                [
                    "1. Keep card entry in hosted UI. Unified Checkout is first. Reference Flex only when there is no other option. Pay by Link and Invoicing stay on their locked destinations.",
                    "2. Locked: SIM/DPM → Unified Checkout; Simple Checkout → Pay by Link; Invoicing → Invoicing. Hosted checkout for added products goes to Unified Checkout. Flex only when Unified Checkout cannot do the job shown in the code. Do not ask the merchant to pick destination.",
                    "3. Server only stores transient session/order ids — not raw PANs.",
                    "4. Configure sandbox keys first; mirror config for production with separate credentials.",
                    "",
                ]
            )
        else:
            lines.extend(
                [
                    "1. Locked: AIM and ANET API (XML or JSON) → direct custom API REST (`/pts/v2/payments` family). SOAP is for ARB and CIM.",
                    "2. Swap ANET auth (API Login + Transaction Key) for JWT. Forms: P12 certificate, shared secret key pair, or REST Client SDK.",
                    "3. Warn that existing CIM profiles and ARB subscriptions need the official PCI-compliant data transfer. New vault work uses customer-scoped TMS instruments. New recurring work uses `/rbs/v1`.",
                    "4. Externalize host via `VAS_SMB_RUN_ENVIRONMENT`. Prove Sandbox, then cut over to Production. There is no dual run.",
                    "",
                ]
            )

        lines.extend(["## Locked product mappings", "", guidance.PRODUCT_MAPPING_TABLE, ""])

        pm_id = (blueprint or {}).get("product_mapping_id")
        if pm_id:
            lines.append(f"- This blueprint ties to product mapping id: `{pm_id}`")
            lines.append("")

        lines.extend(["## ANET → VAS mappings in scope", ""])
        for m in mappings[:8]:
            lines.append(f"- **{m.get('anet')}** → `{m.get('vas')}` — {m.get('notes')}")
        lines.append("")

        lines.extend(["## Field map and flow", ""])
        field_focus = focus_key
        if bp_id == "custom_cim_to_tms" or any(
            token in focus_key for token in ("cim", "tms", "customer information")
        ):
            field_focus = "CIM"
        elif bp_id == "custom_arb_to_rbs" or any(
            token in focus_key for token in ("arb", "rbs", "recurring")
        ):
            field_focus = "ARB"
        lines.append(
            f"- Call `get_field_map` with focus `{field_focus}` (include `CIM` / `ARB` if profiles or subscriptions exist)."
        )
        flow_hint = _flow_hint(style_key, focus_key, pm_id, bp_id)
        lines.append(f"- Call `get_integration_flow` with flow=`{flow_hint}` and environment=`{env.get('id')}`.")
        if pm_id in {"simple_checkout_to_pay_by_link", "invoicing_to_invoicing"} or "invoice" in focus_key or "simple" in focus_key or "link" in focus_key:
            lines.append("- Pointer only for Pay by Link / Invoicing live execution: use `@visaacceptance/mcp`; this MCP drafts the move.")
        lines.append("")

        lines.extend(["## Environment checklist (sandbox then production)", ""])
        lines.append(f"- Current draft VAS host: `VAS_SMB_RUN_ENVIRONMENT={env.get('host_example')}`")
        lines.append(f"- VAS Sandbox: `{ApiHosts.VAS_CAS}` with Sandbox keys.")
        lines.append(f"- VAS Production: `{ApiHosts.VAS_PRODUCTION}` with Production keys.")
        lines.append(f"- VAS SMB Sandbox portal: `{PortalUrls.SANDBOX}`.")
        lines.append(f"- VAS SMB Production portal: `{PortalUrls.PRODUCTION}`.")
        if path_key == "modify_existing":
            lines.append(
                f"- ANET Sandbox XML stays on `{ApiHosts.ANET_SANDBOX}` while the old integration is being replaced."
            )
            lines.append(
                f"- ANET Production XML stays on `{ApiHosts.ANET_PRODUCTION}` while the old integration is being replaced."
            )
            lines.append("- There is no dual run.")
            lines.append("- Do not POST Authorize.Net XML to a VAS host, and do not POST VAS REST to an Authorize.Net host.")
        lines.append(f"- {env.get('notes')}")
        lines.append("- Never share keys across sandbox and production.")
        lines.append("- Cut over host, keys, UC/Flex origins, and webhook URLs together.")
        lines.append("")

        lines.extend(["## Auth plan", ""])
        lines.append(describe_jwt_plan())
        lines.append("")
        lines.append(
            "Treat Optional request and response MLE as required. "
            "GET and DELETE request MLE stays N/A. Finish the JWT and MLE update by March 2027."
        )
        lines.append("")

        lines.extend(
            [
                "## Suggested next MCP calls",
                "",
                f"- `suggest_code_changes` with style=`{style_key}`, auth_mode=`{auth_display}`, focus=`{focus_key}`, path_mode=`{path_key}`",
                "- `get_field_map`, `get_integration_flow`, `get_api_sample`",
                (
                    "- `get_auth_guidance` with mode=`rest_sdk`"
                    if form_key == "rest_sdk"
                    else (
                        f"- `get_auth_guidance` with mode=`{form_key}`"
                        if form_key
                        else "- `get_auth_guidance` with mode=`jwt`. Ask which JWT form to use."
                    )
                ),
                "- `get_host_inventory` and `get_response_code_guide`",
                "- `troubleshoot_integration` if host/auth/webhook/session issues appear",
                (
                    "- `get_code_template` for `uc_session` then `uc_browser` after language and JWT form are answered. Do not start a SIM replacement from `basic_payment`."
                    if style_key == "hosted" or "sim" in focus_key or focus_key in {"uc", "unified checkout"}
                    else "- `get_code_template` for `basic_payment` or `jwt_auth` after language and JWT form are answered"
                ),
                (
                    "- Coding tools refuse while language or JWT form stay unanswered. Do not assume Python or a JWT form."
                    if not form_key
                    else "- Pass the same language and JWT form into `suggest_code_changes` and `get_code_template`."
                ),
                f"- `get_move_checklist` with path_mode=`{path_key}` before production cutover",
                "",
                "## Out of scope for this MCP",
                "",
                "- Executing live charges as a product feature (use official SDKs / `@visaacceptance/mcp` if you need live invoice/link tools).",
                "- Inventing or storing merchant secrets.",
            ]
        )
        return "\n".join(lines).strip()

    def suggest_code_changes(
        self,
        style: str = "custom",
        auth_mode: str = "both",
        focus: str = "payments",
        language: str = "",
        current_stack: str = "anet_xml",
        path_mode: str = "modify_existing",
        answers: str = "",
        files: str = "",
    ) -> str:
        style_key = style.strip().lower() or "custom"
        auth_key = auth_mode.strip().lower() or "jwt"
        focus_key = focus.strip().lower() or "payments"
        stack = current_stack.strip().lower() or "anet_xml"
        path_key = path_mode.strip().lower() or "modify_existing"
        if is_http_signature(auth_key):
            return http_signature_refusal()
        lang, language_error = resolve_coding_language(language, files, answers)
        if language_error:
            return language_error
        if path_key in {"modify", "existing", "migrate"}:
            path_key = "modify_existing"
        if path_key in {"new", "greenfield", "build"}:
            path_key = "build_new"
        if path_key not in {"modify_existing", "build_new"}:
            return errors.unknown_topic(path_mode, ["modify_existing", "build_new"])

        if style_key not in {"hosted", "custom"}:
            return errors.unknown_topic(style, ["hosted", "custom"])

        jwt_aliases = {
            "jwt",
            "p12",
            "certificate",
            "shared_secret",
            "shared secret",
            "rest_sdk",
            "rest client sdk",
            "sdk",
            "both",
            "overview",
            "",
        }
        if auth_key not in jwt_aliases:
            return errors.unknown_topic(
                auth_mode, ["jwt", "p12", "shared_secret", "rest_sdk"]
            )
        answer_map = parse_auth_answers(answers)
        form_key = normalize_jwt_form(auth_key) or normalize_jwt_form(
            str(answer_map.get("jwt_form") or "")
        )
        if not form_key:
            return jwt_form_unanswered_reply()
        form_label = JWT_FORMS.get(form_key, form_key)

        constraints = replacement_constraint_lines(files, answers)
        if isinstance(constraints, str):
            return constraints
        from anet_vas_smb_mcp.tools.migration_tools import _coding_start_gate

        gate = _coding_start_gate(files, answers, jwt_form=form_key, language=lang)
        if gate:
            return gate
        if style_key == "custom" and style.strip().lower() in {"", "custom"}:
            from anet_vas_smb_mcp.utils.destination import (
                files_lock,
                is_hosted_uc_product,
            )
            from anet_vas_smb_mcp.utils.questionnaire import lock_for_claim

            locked = files_lock(files, answers)
            if isinstance(locked, str):
                return locked
            detected = str(locked.get("product") or "unidentified")
            dest = str(locked.get("dest") or "") or lock_for_claim(answer_map)
            if dest in {"unified_checkout", "flex"} or is_hosted_uc_product(detected):
                style_key = "hosted"

        lines = [
            "# Concrete code-change suggestions",
            "",
            f"- Style: `{style_key}`",
            f"- Auth: `{form_key}`",
            f"- Focus: `{focus_key}`",
            f"- Language: `{lang}`",
            f"- Assumed current stack: `{stack}`",
            f"- Path: `{path_key}`",
            f"- JWT form: {form_label}",
            "",
            "## Cross-cutting changes",
            "",
            "1. Add env-based config (see `.env.example`) — remove hardcoded ANET login/transaction keys.",
            "2. Introduce a single `VasSmbClient` (or official REST Client SDK) with pluggable JWT auth.",
            "3. Parameterize base URL for Sandbox vs Production.",
            "4. Add structured logging that redacts secrets, PANs, and P12 passwords.",
            "5. Move the ANET path to VAS. There is no dual run. Prove Sandbox before Production.",
            "6. Apply `get_field_map` replacements before deleting ANET request builders.",
            "",
        ]

        if style_key == "hosted":
            from anet_vas_smb_mcp.utils.destination import files_lock

            locked = files_lock(files, answers)
            dest = "" if isinstance(locked, str) else str(locked.get("dest") or "")
            if dest == "flex":
                lines.extend(_flex_code_changes(lang))
            else:
                lines.extend(_hosted_code_changes(focus_key, lang))
        else:
            lines.extend(_custom_code_changes(focus_key, lang, stack))

        lines.append("## Auth-specific changes")
        lines.append("")
        lines.append(f"JWT form: {form_label}.")
        lines.append(jwt_code_change_suggestions(lang, form_key))
        if form_key == "rest_sdk":
            lines.append("")
            lines.append(official_sdk_resources(lang))
        lines.append("")
        lines.extend(["## Partner and secrets", ""])
        lines.extend(constraints)
        lines.append(f"- {LOGGING_RULE}")
        lines.append("")

        lines.extend(
            [
                "## File-level checklist (typical repo)",
                "",
                "- `config` / settings module: ANET keys → `VAS_SMB_*`",
                "- HTTP client / gateway adapter: XML builder → REST JSON + JWT (hand-built or official REST Client SDK)",
                "- Payment service: charge/capture/refund/void method signatures → `/pts/v2/...`",
                "- Frontend (if hosted): Accept.js / SIM → UC or Microform session flow",
                "- Tests: point at Sandbox host; look up official Sandbox test data — do not fill test cards into the replacement",
                "- Deploy: separate secret stores for sandbox vs production",
                "",
                "## Partner extras",
                "",
                "- Thread `VAS_SMB_SOLUTION_ID` into `clientReferenceInformation.partner.solutionId` only when partner integration was answered yes.",
                "- Ensure merchant id claims are the **transacting** MID.",
            ]
        )
        return "\n".join(lines).strip()


def _render_environment_block(env: dict[str, Any]) -> list[str]:
    lines = [
        f"## {env.get('label')} (`{env.get('id')}`)",
        f"- System: `{env.get('system')}`",
        f"- Host example: `{env.get('host_example')}`",
    ]
    if env.get("env_var"):
        lines.append(f"- Set via: `{env.get('env_var')}`")
    lines.append(f"- Notes: {env.get('notes')}")
    aliases = [
        alias
        for alias in (env.get("aliases") or [])
        if str(alias).strip().lower() != "cas"
    ]
    if aliases:
        lines.append(f"- Aliases: {', '.join(f'`{a}`' for a in aliases)}")
    lines.append("")
    return lines


def _find_environment(envs: list[dict[str, Any]], key: str) -> dict[str, Any] | None:
    for env in envs:
        if env.get("id") == key:
            return env
        aliases = [str(a).lower() for a in (env.get("aliases") or [])]
        if key in aliases:
            return env
    return None


def _flow_hint(
    style: str, focus: str, pm_id: str | None, blueprint_id: str | None = None
) -> str:
    mapping = {
        "sim_dpm_to_uc_flex": "uc_capture_complete",
        "aim_anet_api_to_custom_rest": "custom_rest_payment_refund_void",
        "relay_response_to_uc_flex_webhooks": "uc_capture_complete",
        "silent_post_to_webhooks": "webhook_subscribe_verify",
        "simple_checkout_to_pay_by_link": "pay_by_link_pointer",
        "invoicing_to_invoicing": "invoicing_pointer",
    }
    focus_l = focus.lower()
    bp = (blueprint_id or "").lower()
    if bp == "custom_cim_to_tms" or any(
        token in focus_l for token in ("cim", "tms", "customer information", "customer profile")
    ):
        return "cim_to_tms"
    if bp == "custom_arb_to_rbs" or any(
        token in focus_l for token in ("arb", "rbs", "recurring", "subscription billing")
    ):
        return "arb_to_rbs"
    if pm_id and pm_id in mapping:
        if "flex" in focus_l and "dpm" not in focus_l:
            return "flex_token_payment"
        return mapping[pm_id]
    if "flex" in focus_l and "dpm" not in focus_l:
        return "flex_token_payment"
    if "dpm" in focus_l:
        return "uc_capture_complete"
    if "silent" in focus_l or "webhook" in focus_l:
        return "webhook_subscribe_verify"
    if "invoice" in focus_l:
        return "invoicing_pointer"
    if "simple" in focus_l or "link" in focus_l:
        return "pay_by_link_pointer"
    if "accept" in focus_l:
        return "uc_capture_complete"
    if style == "hosted" or "sim" in focus_l:
        return "uc_capture_complete"
    return "custom_rest_payment_refund_void"


def _pick_blueprint(
    blueprints: list[dict[str, Any]], style: str, focus: str
) -> dict[str, Any] | None:
    styled = [b for b in blueprints if b.get("style") == style]
    if not styled:
        return None
    focus_l = (focus or "").strip().lower()
    default_ids = {
        "hosted": "hosted_sim_dpm_to_uc_flex",
        "custom": "custom_aim_anet_api_to_rest",
    }
    generic = {"", "payments", "payment", "all", "overview"}
    if focus_l not in generic:
        for b in styled:
            blob = f"{b.get('id')} {b.get('title')} {b.get('goal')}".lower()
            if focus_l in blob:
                return b
        aliases = {
            "relay": "hosted_relay_to_uc_flex_webhooks",
            "silent": "custom_silent_post_to_webhooks",
            "invoice": "hosted_invoicing",
            "simple": "hosted_simple_checkout_to_pay_by_link",
            "pay by link": "hosted_simple_checkout_to_pay_by_link",
            "cim": "custom_cim_to_tms",
            "tms": "custom_cim_to_tms",
            "customer information": "custom_cim_to_tms",
            "arb": "custom_arb_to_rbs",
            "rbs": "custom_arb_to_rbs",
            "recurring": "custom_arb_to_rbs",
            "aim": "custom_aim_anet_api_to_rest",
            "sim": "hosted_sim_dpm_to_uc_flex",
            "dpm": "hosted_sim_dpm_to_uc_flex",
            "flex": "hosted_sim_dpm_to_uc_flex",
            "uc": "hosted_sim_dpm_to_uc_flex",
            "unified": "hosted_sim_dpm_to_uc_flex",
            "accept": "hosted_sim_dpm_to_uc_flex",
            "new": "hosted_checkout_new",
        }
        for key, bp_id in aliases.items():
            if key in focus_l:
                match = next((b for b in styled if b.get("id") == bp_id), None)
                if match:
                    return match
    default_id = default_ids.get(style)
    for b in styled:
        if b.get("id") == default_id:
            return b
    return styled[0]


def _flex_code_changes(language: str) -> list[str]:
    return [
        "## Flex code changes",
        "",
        "1. Add a server route that creates the Flex session with `POST /microform/v2/sessions`.",
        "2. Sign that POST with JWT.",
        "3. Name MLE shapes `encryptedRequest` and `encryptedResponse` for that POST. RSA is RSA-OAEP-256. Do not copy a crypto sample.",
        "4. Stop the Authorize.Net form post. Mount Flex Microform fields from the session.",
        "5. Add a return route and confirm the VAS payment id on the server. A browser return is not that confirmation.",
        "6. Add the receipt route and the cancel route from the answered URLs. Do not invent those URLs.",
        "7. Keep secret names on the server. Carry the amount and currency the code or page showed.",
        "8. Sandbox tests: session created, Flex fields mounted, approval and decline confirmed separately. There is no dual run.",
        "9. Coding start: `flex_session`, then `payment_token` if the session did not complete the sale.",
        "10. Unified Checkout cannot do the job shown in the code. Do not start from `POST /uc/v1/sessions`.",
        f"11. Language note (`{mask_text(language)}`): keep secrets server-side only.",
        "",
    ]


def _hosted_code_changes(focus: str, language: str) -> list[str]:
    focus_l = focus.lower()
    if "sim" in focus_l and "simple" not in focus_l:
        return [
            "## SIM code changes",
            "",
            "1. Add a server route that creates the Unified Checkout session with `POST /uc/v1/sessions`.",
            "2. Sign that POST with JWT.",
            "3. Name MLE shapes `encryptedRequest` and `encryptedResponse` for that POST. RSA is RSA-OAEP-256. Do not copy a crypto sample.",
            "4. Stop the SIM form post. Mount Unified Checkout from the session. Load `clientLibrary` and `clientLibraryIntegrity`.",
            "5. Add a return route and confirm the VAS payment id on the server. A browser return is not that confirmation.",
            "6. Add the receipt route and the cancel route from the answered URLs. Do not invent those URLs.",
            "7. Keep secret names on the server. Carry the amount and currency the code or page showed.",
            "8. Sandbox tests: session created, checkout mounted, approval and decline confirmed separately. There is no dual run.",
            "9. Coding start: `uc_session`, then `uc_browser`, then `payment_token` if the session did not complete the sale.",
            "10. Webhooks stay optional. Add `uc.orders.transactionresults` only when fulfillment cannot wait for the shopper to return.",
            f"11. Language note (`{mask_text(language)}`): keep secrets server-side only.",
            "",
        ]
    lines = [
        "## Hosted integration changes",
        "",
        "1. SIM/DPM: replace hosted form posts with Unified Checkout (`POST /uc/v1/sessions`). Reference Flex only when there is no other option.",
        "2. Simple Checkout: replace with Pay by Link (`POST /ipl/v2/payment-links`).",
        "3. Invoicing: use VAS Invoicing (`/invoicing/v2`) — same product family.",
        "4. Relay Response: retire `x_relay_url` pages; complete via Unified Checkout and/or subscribe to Webhooks.",
        "5. Silent Post: replace Silent Post URL with signed webhook subscriptions (verify signature server-side).",
        "6. Frontend: remove SIM/DPM/Accept.js posts; mount Unified Checkout from server-issued session context. Use Flex only when Unified Checkout cannot do the job shown in the code.",
        "7. Add confirm/webhook handler to finalize order state after hosted capture.",
        f"8. Language note (`{mask_text(language)}`): keep secrets server-side only; browser never sees shared secret or P12.",
        "",
    ]
    focus_l = focus.lower()
    if "sim" in focus_l or "dpm" in focus_l or "flex" in focus_l or "checkout" in focus_l:
        lines.insert(
            1,
            "- Focus hint: prioritize Unified Checkout / Flex session APIs for this move.",
        )
    if "simple" in focus_l or "link" in focus_l:
        lines.insert(1, "- Focus hint: prioritize Pay by Link create/list/update APIs.")
    if "invoice" in focus_l:
        lines.insert(1, "- Focus hint: prioritize `/invoicing/v2` create/send/cancel flows.")
    return lines


def _custom_code_changes(focus: str, language: str, stack: str) -> list[str]:
    lines = [
        "## Custom / direct REST changes",
        "",
        "1. Delete or isolate XML/SOAP request builders for charge/void/refund.",
        "2. Add REST models for payment, orderInformation, paymentInformation (match `/pts/v2/payments`).",
        "3. Map response fields: ANET `transId` / response codes → VAS `id` / status / error information.",
        "4. Update idempotency / client reference: use `clientReferenceInformation.code`. Add partner `solutionId` only when a partner signal or a yes answer shows it.",
        "5. Silent Post → Webhooks: remove Silent Post URL handlers; subscribe to notification webhooks and verify signatures.",
        "6. If Relay Response was used with custom pages, complete via UC/Flex and/or the same webhook path.",
        "",
    ]
    if "cim" in focus or "cim" in stack or focus == "tms":
        lines.extend(
            [
                "### CIM → TMS",
                "- Warn that existing CIM profiles need the official PCI-compliant data transfer. Do not invent those steps.",
                "- New vault work: POST /tms/v2/customers then POST /tms/v2/customers/{customerTokenId}/payment-instruments.",
                "- Persist new TMS ids. A standalone instrument cannot be attached to a customer.",
                "",
            ]
        )
    if "arb" in focus or "arb" in stack or focus in {"subscriptions", "rbs"}:
        lines.extend(
            [
                "### ARB → RBS",
                "- Warn that existing ARB subscriptions need the official PCI-compliant data transfer. Do not invent those steps.",
                "- New recurring work: `/rbs/v1/plans` + `/rbs/v1/subscriptions`.",
                "- Point out interval differences. Do not teach ARB numeric limits.",
                "- Re-test billing cycles in Sandbox before Production cutover.",
                "",
            ]
        )
    if focus in {"payments", "all"} or "aim" in stack or "xml" in stack:
        lines.extend(
            [
                "### Payments",
                "- `charge` → `POST /pts/v2/payments` (`processingInformation.capture` true/false as needed).",
                "- `priorAuthCapture` → `POST /pts/v2/payments/{id}/captures`.",
                "- `refund` → `POST /pts/v2/payments/{id}/refunds`. `{id}` is the transaction ID returned in the capture or sale response.",
                "- `void` → matching `/voids` or `/reversals` endpoints.",
                "",
            ]
        )
    lines.append(f"Language note (`{mask_text(language)}`): prefer stdlib + existing HTTP client; avoid new heavy frameworks for the POC.")
    lines.append("")
    return lines

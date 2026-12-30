"""Docs / migration tool handlers (no credentials required)."""

from __future__ import annotations

import json
import re
from typing import Any

from anet_vas_smb_mcp.domain.common import JWT_AUTH_ALIASES, normalize_path_mode
from anet_vas_smb_mcp.domain.destination import is_hosted_uc_product, rewrite_flex_text
from anet_vas_smb_mcp.domain.inventory_context import (
    InventoryContext,
    build_inventory_context,
)
from anet_vas_smb_mcp.domain.questions import _open_questions, partner_decision
from anet_vas_smb_mcp.prompts import errors, guidance, security
from anet_vas_smb_mcp.services.jwt_auth import (
    describe_jwt_plan,
    jwt_auth_template,
    jwt_code_change_suggestions,
    jwt_form_unanswered_reply,
    normalize_jwt_form,
    official_sdk_resources,
    p12_setup_steps,
    parse_auth_answers,
    rest_sdk_setup_reply,
    shared_secret_setup_steps,
    unanswered_form_overview,
)
from anet_vas_smb_mcp.tools.audience_reports import (
    BUSINESS_AUDIENCES,
    business_checklist,
    normalize_audience,
    unknown_audience_reply,
)
from anet_vas_smb_mcp.tools.inventory_tools import resolve_coding_language
from anet_vas_smb_mcp.tools.move_templates import (
    NEW_TEMPLATES,
    db_id_migration_template,
    sandbox_smoke_script_template,
)
from anet_vas_smb_mcp.utils.catalog import (
    known_catalog_endpoints,
    load_api_catalog,
    load_guidance_catalog,
    looks_like_catalog_endpoint,
)
from anet_vas_smb_mcp.utils.constants import ApiHosts, PortalUrls
from anet_vas_smb_mcp.utils.questionnaire import lock_for_claim, walk_product
from anet_vas_smb_mcp.utils.ready_answers import normalize_locale
from anet_vas_smb_mcp.utils.redact import mask_text
from anet_vas_smb_mcp.utils.skill_gates import (
    conflict_stop_for_product,
    product_from_concept,
    start_refusal,
)
from anet_vas_smb_mcp.utils.triage import (
    closest_names,
    http_signature_answer_lines,
    refund_branch_lines,
)


def load_guidance_catalog_mle() -> str:
    catalog = load_guidance_catalog()
    mle = catalog.get("mle") or {}
    if not mle:
        return ""
    request = mle.get("request_body") or {}
    response = mle.get("response_body") or {}
    return "\n".join(
        [
            f"- Rule: {mle.get('rule')}",
            f"- Request body: `{json.dumps(request)}`",
            f"- Response body: `{json.dumps(response)}`",
            f"- RSA: `{mle.get('rsa')}`",
            f"- Docs: {mle.get('docs')}",
            f"- Webhook MLE: {mle.get('webhook_mle')}",
            "- Do not copy crypto samples. Name the keys and encrypted shapes only.",
        ]
    )


class MigrationToolHandler:
    def get_integration_overview(self) -> str:
        catalog = load_api_catalog()
        docs = catalog.get("docs", {})
        deadlines = catalog.get("deadlines", {})
        links = "\n".join(f"- **{k}**: {v}" for k, v in docs.items())
        return (
            f"{guidance.OVERVIEW}\n\n"
            f"## Deadlines\n"
            f"- Finish JWT and MLE update: `{deadlines.get('jwt_and_mle_update')}`\n"
            f"- MLE mandatory: `{deadlines.get('mle_mandatory')}`\n\n"
            f"## Official docs\n{links}\n\n"
            f"{security.SECURITY_GUIDELINES}"
        )

    def list_vas_smb_apis(self, detailed: bool = False) -> str:
        catalog = load_api_catalog()
        apis = [
            api
            for api in catalog.get("apis", [])
            if str(api.get("id") or "").strip().lower() != "boarding"
        ]
        if not detailed:
            compact = [
                {"id": a.get("id"), "name": a.get("name"), "base_path": a.get("base_path")}
                for a in apis
            ]
            return json.dumps(compact, separators=(",", ":"))
        return json.dumps(apis, indent=2)

    def get_product_mapping_table(self) -> str:
        """Return the locked ANET → VAS product mapping table."""
        catalog = load_api_catalog()
        rows = catalog.get("product_mappings", [])
        lines = [
            "# Locked ANET → VAS product mappings",
            "",
            "| ANET | VAS | Style |",
            "|------|-----|-------|",
        ]
        for row in rows:
            anet = ", ".join(row.get("anet") or [])
            vas = row.get("vas_heading") or " or ".join(row.get("vas") or [])
            lines.append(f"| {anet} | {vas} | `{row.get('style')}` |")
        lines.extend(["", "## Detail", ""])
        for row in rows:
            lines.extend(_render_locked_mapping(row))
            lines.append("")
        companions = catalog.get("companion_mappings") or []
        if companions:
            lines.extend(["## Products that follow the current integration", ""])
            for row in companions:
                lines.append(f"### {row.get('anet')}")
                lines.append(f"- **VAS**: {row.get('vas')}")
                lines.append(f"- **Notes**: {row.get('notes')}")
                lines.append("")
        compass_meta = catalog.get("compass_source") or {}
        if compass_meta:
            lines.extend(
                [
                    "## Compass source",
                    "",
                    f"- Repo: `{compass_meta.get('repo')}`",
                    f"- Content: `{compass_meta.get('content_path')}`",
                    f"- {compass_meta.get('notes') or compass_meta.get('note')}",
                ]
            )
        return "\n".join(lines).strip()

    def map_anet_concept(self, anet_concept: str, files: str = "", answers: str = "") -> str:
        refusal = start_refusal()
        if refusal:
            return refusal
        product = product_from_concept(anet_concept)
        flex_lock = False
        walk = ""
        dest = ""
        if files.strip() or str(answers or "").strip():
            ctx = build_inventory_context(files, answers)
            locked = ctx.as_lock()
            if isinstance(locked, str):
                return locked
            walk = str(locked.get("product") or "")
            dest = str(locked.get("dest") or "")
            flex_lock = bool(locked.get("flex"))
        if product and not flex_lock:
            conflict = conflict_stop_for_product(product)
            if conflict:
                return conflict
        catalog = load_api_catalog()
        needle = " ".join(anet_concept.strip().lower().split())
        support = _support_concept_reply(needle)
        if support:
            return support
        needle = CONCEPT_REDIRECTS.get(needle, needle)
        if needle in {"payment", "payments"}:
            if dest == "unified_checkout" or dest == "flex":
                needle = "sim"
            elif dest == "pay_by_link":
                needle = "simple checkout"
            elif dest == "webhooks":
                needle = "silent post"
            elif dest == "tms":
                needle = "accept customer"
            elif dest == "subscriptions":
                needle = "arb"
            else:
                needle = "aim"
        elif walk == "Simple Checkout" and needle in {"sim", "dpm", "accept hosted", "accept.js", "accept_js"}:
            needle = "simple checkout"
        product_hits = _match_product_mappings(catalog.get("product_mappings", []), needle)
        mappings: list[dict[str, Any]] = catalog.get("anet_to_vas_mappings", [])
        hits = [
            m
            for m in mappings
            if _term_matches(needle, str(m.get("anet") or "").lower())
            or _term_matches(needle, str(m.get("vas") or "").lower())
        ]
        if not product_hits and not hits:
            token = next((t for t in re.split(r"[^a-z0-9.]+", needle) if t in _TOKEN_REDIRECTS), "")
            if token and token != needle:
                return self.map_anet_concept(_TOKEN_REDIRECTS[token], files=files, answers=answers)
            known = [str(m.get("anet", "")) for m in mappings]
            catalog_names: list[str] = []
            for row in catalog.get("product_mappings", []):
                catalog_names.extend(str(a) for a in (row.get("anet") or []))
            closest = closest_names(needle, catalog_names + known, limit=5)
            return (
                f"No direct mapping for `{mask_text(anet_concept)}`.\n\n"
                "Closest catalog names:\n"
                + "\n".join(f"- {k}" for k in closest)
                + "\n\nName the Authorize.Net product the code shows, or finish the questionnaire. "
                "Do not start from `SIM` while the product is unidentified. "
                "`get_product_mapping_table` lists every locked mapping."
            )
        lines = ["# ANET → VAS mapping results", ""]
        companion_hits, remaining_hits = _split_companion_hits(needle, hits)
        if companion_hits:
            lines.append("## Companion mappings")
            lines.append("")
            for hit in companion_hits:
                lines.append(f"### {hit.get('anet')}")
                lines.append(f"- **VAS**: {hit.get('vas')}")
                lines.append(f"- **Notes**: {hit.get('notes')}")
                lines.append("")
        if product_hits:
            lines.append("## Locked product mappings")
            lines.append("")
            for row in product_hits:
                rendered = _render_locked_mapping(row)
                if flex_lock:
                    rendered = [rewrite_flex_text(line) for line in rendered]
                    rendered.append("- Destination id: `flex`")
                    rendered.append("- Flex session path: `POST /microform/v2/sessions`.")
                    rendered.append("- Unified Checkout cannot do the job shown in the code.")
                lines.extend(rendered)
                lines.append("")
        if remaining_hits:
            lines.append("## Catalog detail")
            lines.append("")
            for hit in remaining_hits:
                lines.append(f"### {hit.get('anet')}")
                lines.append(f"- **VAS**: {hit.get('vas')}")
                lines.append(f"- **Notes**: {hit.get('notes')}")
                lines.append("")
        lines.extend(
            [
                "## Next MCP calls",
                "",
                f"- `get_field_map` with anet_concept=`{mask_text(anet_concept)}`",
                "- `get_integration_flow` for the locked destination (UC, Flex, custom REST, CIM→TMS, ARB→RBS, webhooks, or pointers)",
                "- `get_auth_guidance` for JWT",
                "- `get_environment_guide` with topic=`hosts`",
                "- `get_response_code_guide`",
                "- `get_api_sample` for placeholder request/response shapes",
                "- `draft_integration_blueprint` then `suggest_code_changes`",
            ]
        )
        return "\n".join(lines).strip()

    def get_auth_guidance(
        self,
        mode: str = "overview",
        language: str = "",
        environment: str = "",
        answers: str = "",
        sdk_signing_key: str = "",
        include_heading: bool = True,
    ) -> str:
        catalog = load_api_catalog()
        modes = catalog.get("auth_modes", [])
        mode_key = mode.strip().lower()
        out_of_scope = catalog.get("out_of_scope_auth") or {}
        answer_map = parse_auth_answers(answers)
        if not language.strip():
            language = str(answer_map.get("language") or "")
        if not environment.strip():
            environment = str(answer_map.get("environment") or "")
        if not sdk_signing_key.strip():
            sdk_signing_key = str(answer_map.get("sdk_signing_key") or "")
        if mode_key in {"http_signature", "signature", "shared_secret_headers", "both"}:
            jwt_body = self.get_auth_guidance(
                "jwt",
                language=language,
                environment=environment,
                answers=answers,
                sdk_signing_key=sdk_signing_key,
                include_heading=False,
            )
            return (
                "# Authentication guidance\n\n"
                "This guide uses JWT only. Ask which JWT form to use.\n\n"
                + "\n".join(http_signature_answer_lines())
                + "\n\n"
                "JWT forms: P12 certificate, shared secret key pair, and REST Client SDK. "
                "No one form is the only default.\n\n"
                + jwt_body
            )
        if mode_key in {"oauth"}:
            return (
                "# Authentication guidance\n\n"
                f"{out_of_scope.get('oauth') or 'OAuth is excluded for now.'}\n\n"
                "This guide uses JWT only."
            )
        if mode_key not in JWT_AUTH_ALIASES:
            match = next((m for m in modes if m.get("id") == mode_key), None)
            if not match:
                available = [str(m.get("id")) for m in modes] + [
                    "overview",
                    "p12",
                    "shared_secret",
                    "rest_sdk",
                ]
                return errors.unknown_topic(mode, available)

        form = normalize_jwt_form(mode_key) or normalize_jwt_form(str(answer_map.get("jwt_form") or ""))
        jwt_mode: dict[str, Any] = next((m for m in modes if m.get("id") == "jwt"), modes[0] if modes else {})
        blocks = [
            *(["# Authentication guidance", ""] if include_heading else []),
            "This guide uses **JWT only**. OAuth is excluded for now.",
            "JWT forms: P12 certificate, shared secret key pair, and REST Client SDK. No one form is the only default.",
            "",
            f"## {jwt_mode.get('label')} (`{jwt_mode.get('id')}`)",
            f"- Best for: {jwt_mode.get('best_for')}",
            f"- Note: {jwt_mode.get('note')}",
        ]
        forms = jwt_mode.get("forms") or []
        if forms:
            blocks.append("- Forms: " + "; ".join(forms))
        if not form:
            blocks.extend(
                [
                    "",
                    unanswered_form_overview(),
                    "",
                    security.SECURITY_GUIDELINES,
                    "",
                    describe_jwt_plan(),
                    "",
                    "Do not dump signing-algorithm construction recipes. Name the required JWT claims and ask which form to use.",
                ]
            )
            mle = load_guidance_catalog_mle()
            if mle:
                blocks.extend(["", "## MLE", "", mle])
            return "\n".join(blocks).strip()

        if form == "p12":
            blocks.extend(["", p12_setup_steps(environment), "", describe_jwt_plan()])
        elif form == "shared_secret":
            blocks.extend(["", shared_secret_setup_steps(environment), "", describe_jwt_plan()])
        else:
            blocks.extend(
                [
                    "",
                    rest_sdk_setup_reply(
                        language=language,
                        environment=environment,
                        sdk_signing_key=sdk_signing_key,
                        allow_new_package=str(answer_map.get("sdk_new_package") or ""),
                        tls_proxy=str(answer_map.get("sdk_tls_proxy") or ""),
                    ),
                ]
            )
        blocks.extend(
            [
                "",
                security.SECURITY_GUIDELINES,
                "",
                jwt_code_change_suggestions(language, form),
            ]
        )
        # Keep structural claim names via describe_jwt_plan. Do not dump signing-algorithm recipes.
        mle = load_guidance_catalog_mle()
        if mle:
            blocks.extend(["", "## MLE", "", mle])
        return "\n".join(blocks).strip()

    def get_host_inventory(self) -> str:
        catalog = load_api_catalog()
        inventory = catalog.get("host_inventory") or {}
        lines = [
            "# Production and Sandbox host inventory",
            "",
            "One inventory for human users and AI/LLM readers.",
            "Call the environments Production and Sandbox. Do not lead with CAS.",
            "",
            "## Labels",
            "",
        ]
        for label in inventory.get("labels") or ["Production", "Sandbox"]:
            lines.append(f"- {label}")
        anet = inventory.get("anet_api") or {}
        vas = inventory.get("vas_api") or {}
        portals = inventory.get("vas_smb_portals") or {}
        forms = inventory.get("anet_forms_and_scripts") or {}
        webhooks = inventory.get("anet_webhook_management") or {}
        lines.extend(
            [
                "",
                "## Authorize.Net API hosts",
                "",
                f"- Production: `{anet.get('production')}`",
                f"- Sandbox: `{anet.get('sandbox')}`",
                "",
                "## VAS API hosts",
                "",
                f"- Sandbox: `{vas.get('sandbox')}`",
                f"- Production: `{vas.get('production')}`",
                "",
                "## VAS SMB portals",
                "",
                f"- Sandbox: `{portals.get('vas_smb_sandbox')}`",
                f"- Production: `{portals.get('vas_smb_production')}`",
                "",
                "## Authorize.Net forms and scripts",
                "",
            ]
        )
        for key, value in forms.items():
            lines.append(f"- `{key}`: `{value}`")
        lines.extend(
            [
                "",
                "## Authorize.Net webhook management",
                "",
                f"- Sandbox: `{webhooks.get('sandbox')}`",
                f"- Production: `{webhooks.get('production')}`",
                f"- Production label: {webhooks.get('production_label')}",
                "",
            ]
        )
        lines.extend(["## Notes", ""])
        for note in inventory.get("notes") or []:
            lines.append(f"- {note}")
        return "\n".join(lines).strip()

    def get_response_code_guide(self, status: str = "", reason: str = "") -> str:
        catalog = load_api_catalog()
        codes = catalog.get("response_codes") or {}
        test_pages = codes.get("sandbox_test_data") or []
        source = codes.get("source")
        payment = list(codes.get("payment") or [])
        needle_status = status.strip().upper()
        needle_reason = reason.strip().upper()
        filtered = bool(needle_status or needle_reason)
        if filtered:
            asked = [
                row
                for row in payment
                if (
                    not needle_status
                    or str(row.get("status") or "").upper() == needle_status
                    or str(row.get("http") or "") == needle_status
                )
                and (not needle_reason or str(row.get("reason") or "").upper() == needle_reason)
            ]
        else:
            asked = payment
        lines = ["# Response-code guide", ""]
        heading = f"Rows you asked about ({len(asked)})" if filtered else f"Payment rows ({len(asked)})"
        lines.extend([f"## {heading}", ""])
        if not asked:
            lines.append("No payment rows matched that status or reason. Call without filters for every row.")
        for label, group in _group_response_rows(asked):
            lines.extend([f"### {label}", ""])
            for row in group:
                lines.append(
                    f"- HTTP `{row.get('http')}` status `{row.get('status')}` "
                    f"reason `{row.get('reason')}`: {_clean_response_message(str(row.get('message') or ''))}"
                )
            lines.append("")
        shown = {str(row.get("status") or "").upper() for row in asked}
        first = [(name, text) for name, text in RESPONSE_NEXT_STEPS if name in shown]
        rest = [(name, text) for name, text in RESPONSE_NEXT_STEPS if name not in shown]
        lines.extend(["## Next step by status", ""])
        for name, text in first + rest:
            lines.append(f"- `{name}`: {text}")
        lines.extend(
            [
                "",
                "## Rules",
                "",
                "- This MCP does not send a payment. The developer runs the Sandbox check on the official pages below; this reply does not copy those card tables. Do not put a test card from those pages into a coding start, a sample body, or a written replacement.",
                f"- Payment decline status is `{codes.get('payment_decline_status')}` (a testing page may print DECLINE). A session create failure, a shopper who cancelled, INVALID_REQUEST, and held for review are separate outcomes, not declines.",
                f"- Authorize.Net success ({codes.get('anet_success')}) maps to `AUTHORIZED`. Authorize.Net responseCode 4 stays unpaired as an API crosswalk. Describe each published held-for-review label separately.",
                "- Do not merge unpublished Authorize.Net testing-card tables, or the different Sandbox test-data lists, into one table.",
                "",
                "## Official pages",
                "",
                f"- Response codes: {source}",
            ]
        )
        for page in test_pages:
            lines.append(f"- {page.get('name')}: {page.get('url')}")
        lines.append(
            "- No VAS SMB-specific Sandbox test-data page is in this catalog yet; the pages above are the "
            "general Visa Acceptance Sandbox pages."
            + (f" Confirmed on {codes.get('confirmed_on')}." if codes.get("confirmed_on") else "")
        )
        if not filtered or needle_status == "AUTHORIZED_PENDING_REVIEW":
            lines.extend(["", "## Best supported Authorize.Net map", ""])
            for item in codes.get("best_supported_map") or []:
                lines.append(f"- {item}")
        if not filtered:
            lines.extend(["", "## Other success statuses", ""])
            for name, value in (codes.get("other_success_statuses") or {}).items():
                lines.append(f"- {name}: `{value}`")
        return "\n".join(lines).strip()

    def get_migration_checklist(
        self,
        path_mode: str = "modify_existing",
        audience: str = "developer",
        refund_window_days: str = "",
    ) -> str:
        who = normalize_audience(audience)
        if not who:
            return unknown_audience_reply(mask_text(audience))
        if who in BUSINESS_AUDIENCES:
            window = str(refund_window_days or "").strip()
            extra = (
                f"\n\nRefund window named for this move: {window} days."
                if window.isdigit()
                else "\n\nRefund window: still open. Name how many days pre-cutover Authorize.Net payments stay refundable."
            )
            return business_checklist() + extra
        key = normalize_path_mode(path_mode)
        if key not in {"modify_existing", "build_new"}:
            return errors.unknown_topic(path_mode, ["modify_existing", "build_new"])
        extra = (
            guidance.CHECKLIST_MODIFY_EXISTING
            if key == "modify_existing"
            else guidance.CHECKLIST_BUILD_NEW
        )
        from anet_vas_smb_mcp.tools.ops_deliverables import cutover_runbook

        return (
            guidance.MIGRATION_CHECKLIST
            + "\n\n"
            + extra
            + "\n\n"
            + guidance.CHECKLIST_CUTOVER
            + "\n\n"
            + cutover_runbook(refund_window_days)
        )

    def get_code_template(
        self,
        template_type: str = "basic_payment",
        language: str = "",
        files: str = "",
        answers: str = "",
        jwt_form: str = "",
    ) -> str:
        catalog = load_api_catalog()
        templates = catalog.get("templates", {})
        key = template_type.strip().lower()
        ctx = build_inventory_context(files, answers)
        if key in {"", "basic_payment", "uc_session"}:
            locked = ctx.as_lock()
            if isinstance(locked, str):
                return locked
            detected = str(locked.get("product") or "unidentified")
            dest = str(locked.get("dest") or "") or lock_for_claim(locked.get("answers") or {})
            if dest == "flex" and key in {"", "basic_payment", "uc_session"}:
                key = "flex_session"
            elif dest == "tms" and key in {"", "basic_payment", "uc_session"}:
                return (
                    "# Coding start refused\n\n"
                    "Accept Customer locks to TMS REST manage. There is no payment template and no "
                    "Unified Checkout session. Call `get_catalog_endpoint` for the TMS manage path, "
                    "and `get_code_template` with `jwt_auth` after language and JWT form are answered.\n"
                )
            elif dest == "reporting" and key in {"", "basic_payment", "uc_session"}:
                return (
                    "# Coding start refused\n\n"
                    "Reporting-only code locks to reporting REST. Payments REST is not the destination. "
                    "Call `get_field_map` with `Reporting`, then `get_catalog_endpoint` for the related "
                    "reporting REST path. There is no payment template and no Unified Checkout session.\n"
                )
            elif dest == "subscriptions" and key in {"", "basic_payment", "uc_session"}:
                return (
                    "# Coding start refused\n\n"
                    "ARB-only code locks to Subscriptions REST. There is no payment template and no "
                    "Unified Checkout session. Call `get_field_map` with `ARB`, then `get_catalog_endpoint` "
                    "for `/rbs/v1`. Existing subscriptions need the official PCI-compliant data transfer. "
                    "This guide does not invent those steps. Do not teach ARB numeric limits.\n"
                )
            elif key in {"", "basic_payment"} and (dest == "unified_checkout" or is_hosted_uc_product(detected)):
                key = "uc_session"
        if key in {"http_signature_headers", "http_signature"}:
            return (
                "This guide uses JWT only. Ask which JWT form to use.\n\n"
                + "\n".join(http_signature_answer_lines())
                + "\n\n"
                + describe_jwt_plan()
                + "\n\n"
                + jwt_code_change_suggestions(language.strip().lower(), jwt_form)
            )
        if key == "db_id_migration":
            return db_id_migration_template()
        if key not in templates and key != "flex_session":
            known = list(templates.keys()) + ["flex_session"]
            if looks_like_catalog_endpoint(template_type):
                known = known_catalog_endpoints()
            return errors.unknown_topic(template_type, known)

        if ctx.error:
            return ctx.error
        if ctx.mixed_reply:
            return ctx.mixed_reply
        constraints = ctx.constraints
        partner = partner_decision(ctx.facts, ctx.answer_map)
        gate = _coding_start_gate(files, answers, jwt_form=jwt_form, language=language, context=ctx)
        if gate:
            return gate

        answer_map = parse_auth_answers(answers)
        form = normalize_jwt_form(jwt_form) or normalize_jwt_form(
            str(answer_map.get("jwt_form") or "")
        )

        if key in {"jwt_auth", "jwt"}:
            if not form:
                return jwt_auth_template("", jwt_form)
            lang, language_error = resolve_coding_language(language, files, answers, facts=ctx.facts)
            if language_error:
                return language_error
            body = jwt_auth_template(lang, form)
            return body + "\n\n" + "\n".join(constraints) + "\n- " + security.LOGGING_RULE

        if key in {"uc_browser", "environment_switch", "partner_solution_id"}:
            lang = language.strip().lower()
            if key == "uc_browser":
                body = _uc_browser_template()
            elif key == "partner_solution_id":
                body = _partner_solution_template(lang, partner)
            else:
                body = _environment_switch_template()
            return body + "\n\n" + "\n".join(constraints) + "\n- " + security.LOGGING_RULE

        lang, language_error = resolve_coding_language(language, files, answers, facts=ctx.facts)
        if language_error:
            return language_error
        if not form:
            return jwt_form_unanswered_reply()
        answered = _answered_values(answer_map)
        if key == "basic_payment":
            body = _hosted_redirect_lines(ctx) + _fill_answered(
                _basic_payment_template(lang, partner, form), answered, lang
            )
        elif key == "uc_session":
            body = _uc_session_template(lang, form) + _answered_session_lines(answered)
        elif key == "flex_session":
            body = _flex_session_template(lang, form) + _answered_session_lines(answered)
        elif key == "payment_token":
            body = _payment_token_template(lang, form)
        elif key in NEW_TEMPLATES:
            body = NEW_TEMPLATES[key](lang)
        elif key == "db_id_migration":
            body = db_id_migration_template()
        elif key == "sandbox_smoke_script":
            body = sandbox_smoke_script_template(lang, form)
        else:
            return errors.unknown_topic(template_type, list(templates.keys()))
        return body + "\n\n" + "\n".join(constraints) + "\n- " + security.LOGGING_RULE


_CAPTURE_TRUE = {"capture", "sale", "auth_capture", "authcapture", "auth capture", "yes", "true"}
_CAPTURE_FALSE = {"auth_only", "authonly", "auth only", "authorize", "authorize only", "authorization", "no", "false"}


def _answered_values(answers: dict[str, Any]) -> dict[str, str]:
    """Merchant answers that fill template placeholders. Inventory samples never do."""
    values: dict[str, str] = {}
    currency = str(answers.get("currency") or "").strip().upper()
    if re.fullmatch(r"[A-Z]{3}", currency):
        values["currency"] = currency
    country = str(answers.get("country") or "").strip().upper()
    if re.fullmatch(r"[A-Z]{2}", country):
        values["country"] = country
    locale_status, locale = normalize_locale(answers.get("locale") or "")
    if locale_status == "ok":
        values["locale"] = locale
    sale = str(answers.get("sale_type") or answers.get("capture") or answers.get("x_type") or "").strip().lower()
    first = sale.split(",")[0].strip()
    if first in _CAPTURE_TRUE or sale in _CAPTURE_TRUE:
        values["capture"] = "true"
    elif first in _CAPTURE_FALSE or sale in _CAPTURE_FALSE or sale.startswith("authorize only"):
        values["capture"] = "false"
    return values


def _fill_answered(body: str, answered: dict[str, str], language: str = "") -> str:
    if answered.get("currency"):
        body = body.replace("<CURRENCY_FROM_INVENTORY_OR_ANSWER>", answered["currency"])
    if answered.get("capture"):
        literal = answered["capture"]
        if language.strip().lower() in {"python", "py"}:
            literal = "True" if literal == "true" else "False"
        body = body.replace('"<CAPTURE_FROM_INVENTORY_SALE_TYPE>"', literal)
        body = body.replace("<CAPTURE_FROM_INVENTORY_SALE_TYPE>", literal)
    return body


def _answered_session_lines(answered: dict[str, str]) -> str:
    parts = [f"{name} `{answered[name]}`" for name in ("country", "locale", "currency") if answered.get(name)]
    if not parts:
        return ""
    return "\n\nAnswered session values (from the user, not a sample): " + ", ".join(parts) + "."


def _coding_start_gate(
    files: str,
    answers: str,
    jwt_form: str = "",
    language: str = "",
    context: InventoryContext | None = None,
) -> str:
    """Wait for the same claim and required start answers, including when files are omitted."""
    ctx = context or build_inventory_context(files, answers)
    if ctx.error:
        return ctx.error
    if ctx.mixed_reply:
        return ctx.mixed_reply
    answer_map = dict(ctx.answer_map)
    if jwt_form.strip():
        answer_map.setdefault("jwt_form", jwt_form.strip())
    if language.strip():
        answer_map.setdefault("language", language.strip())
    facts = dict(ctx.facts) if ctx.facts else {"code_product": "unidentified", "companions": []}
    product = ctx.product or "unidentified"
    if not str(files or "").strip():
        answer_map.setdefault("wants_assessment", "yes")
    product = walk_product(product if product != "unidentified" else ctx.code_product, answer_map)
    questions = [
        item
        for item in _open_questions(product, facts, answer_map)
        if item.get("required") and item.get("stage", "start") == "start"
    ]
    if not questions:
        return ""
    lines = [
        "# Coding start refused",
        "",
        "Required answers are still open. Ask and wait. A sample, a usual option, and silence are not answers.",
        "Questionnaire answers are user claims, not code signals. They do not skip this gate.",
        "",
        "## Open required questions",
        "",
    ]
    for item in questions:
        lines.append(f"- `{item['id']}`: {item['question']}")
    return "\n".join(lines)


def _hosted_redirect_lines(ctx: InventoryContext) -> str:
    """basic_payment on a hosted or card-on-page source points to the locked session start."""
    if not ctx.files.strip():
        return ""
    locked = ctx.as_lock()
    if isinstance(locked, str):
        return ""
    product = str(locked.get("product") or "")
    dest = str(locked.get("dest") or "")
    if dest == "flex":
        return (
            f"### Coding start for `{product}`: `flex_session`\n\n"
            f"The source is `{product}`, and Unified Checkout cannot do the job shown in the code. "
            "Start from `get_code_template` with `flex_session`, not `basic_payment` or `uc_session`. "
            "The payment sketch below is only the server payment after the transient token.\n\n"
        )
    if not is_hosted_uc_product(product) and dest != "unified_checkout":
        return ""
    return (
        f"### Coding start for `{product}`: `uc_session`, then `uc_browser`\n\n"
        f"The source is `{product}`, which locks to Unified Checkout. Start from `get_code_template` with `uc_session`, "
        "not `basic_payment`. The payment sketch below is only the server payment after the transient token.\n\n"
    )


def _coding_language_label(language: str) -> str:
    key = (language or "").strip().lower()
    if key in {"node", "nodejs", "javascript", "js", "ts", "typescript"}:
        return "Node.js"
    if key in {"python", "py"}:
        return "Python"
    if key in {"java"}:
        return "Java"
    if key in {"php"}:
        return "PHP"
    if key in {"ruby"}:
        return "Ruby"
    if key in {"dotnet", "dotnet_framework", "csharp", "c#", ".net"}:
        return ".NET"
    if key in {"dotnet_standard", "netstandard"}:
        return ".NET Standard"
    return language.strip() or "answered language"


def _auth_env_notes(jwt_form: str) -> str:
    form = normalize_jwt_form(jwt_form)
    if form == "p12":
        return (
            "JWT form: P12 certificate. Placeholders: `VAS_SMB_MERCHANT_ID`, `VAS_SMB_API_KEY_ID`, "
            "`VAS_SMB_P12_PATH`, `VAS_SMB_P12_PASSWORD`."
        )
    if form == "shared_secret":
        return (
            "JWT form: shared secret key pair. Placeholders: `VAS_SMB_MERCHANT_ID`, "
            "`VAS_SMB_API_KEY_ID`, `VAS_SMB_SECRET_KEY`."
        )
    return (
        "JWT form: REST Client SDK. Use the official SDK for JWT construction. "
        "Keep `VAS_SMB_*` placeholders. Call `get_auth_guidance` mode=`rest_sdk` for install and config."
    )


def _basic_payment_template(
    language: str, partner: str = "", jwt_form: str = ""
) -> str:
    form = normalize_jwt_form(jwt_form)
    partner_yes = partner == "yes"
    node_partner = (
        "\n    partner: { solutionId: process.env.VAS_SMB_SOLUTION_ID }" if partner_yes else ""
    )
    python_partner = (
        ',\n        "partner": {"solutionId": os.getenv("VAS_SMB_SOLUTION_ID")}' if partner_yes else ""
    )
    label = _coding_language_label(language)
    auth_note = _auth_env_notes(form)
    sdk_block = (
        "\n\n" + official_sdk_resources(language)
        if form == "rest_sdk"
        else ""
    )
    header = f"""### basic_payment ({label} sketch — placeholders only)

AIM coding start. Names `POST /pts/v2/payments`. Placeholders are not merchant facts.
A SIM coding start uses `uc_session`, not `basic_payment`.
Hosted checkout completes with a transient token and posts no card number.
Do not include a card number until the code or the user supplied one.
Keep `VAS_SMB_*` names as placeholders. Place them in the secret store the inventory showed.
MLE shapes: `encryptedRequest` and `encryptedResponse`. RSA is RSA-OAEP-256. Do not copy a crypto sample.
{auth_note}
{security.LOGGING_RULE}"""

    if form == "rest_sdk":
        return f"""{header}

Use the official REST Client SDK for the payment call. Do not invent a second hand-built signing helper.
Body placeholders only:

- `clientReferenceInformation.code`: `<ORDER_CODE_FROM_CODE_OR_ANSWER>`
- `processingInformation.capture`: `<CAPTURE_FROM_INVENTORY_SALE_TYPE>`
- `orderInformation.amountDetails.totalAmount`: `<AMOUNT_FROM_INVENTORY_OR_ANSWER>`
- `orderInformation.amountDetails.currency`: `<CURRENCY_FROM_INVENTORY_OR_ANSWER>`
{sdk_block}
""".strip()

    if language in {"node", "nodejs", "javascript", "ts", "typescript"}:
        secret_line = (
            "const p12Path = process.env.VAS_SMB_P12_PATH;"
            if form == "p12"
            else "const secretKey = process.env.VAS_SMB_SECRET_KEY;"
        )
        return f"""{header}

```js
// Fill from env — never hardcode secrets
const merchantId = process.env.VAS_SMB_MERCHANT_ID;
const apiKeyId = process.env.VAS_SMB_API_KEY_ID;
{secret_line}
const baseUrl = process.env.VAS_SMB_RUN_ENVIRONMENT;

const body = {{
  clientReferenceInformation: {{
    code: "<ORDER_CODE_FROM_CODE_OR_ANSWER>",{node_partner}
  }},
  processingInformation: {{ capture: "<CAPTURE_FROM_INVENTORY_SALE_TYPE>" }},
  orderInformation: {{
    amountDetails: {{
      totalAmount: "<AMOUNT_FROM_INVENTORY_OR_ANSWER>",
      currency: "<CURRENCY_FROM_INVENTORY_OR_ANSWER>"
    }}
  }}
}};

// POST `${{baseUrl}}/pts/v2/payments` with JWT Authorization Bearer headers
```
""".strip()

    if language in {"python", "py"}:
        secret_lines = (
            "p12_path = os.environ.get(\"VAS_SMB_P12_PATH\")\n"
            "p12_password = os.environ.get(\"VAS_SMB_P12_PASSWORD\")"
            if form == "p12"
            else "secret_key = os.environ.get(\"VAS_SMB_SECRET_KEY\")"
        )
        return f"""{header}

```python
import os

merchant_id = os.environ["VAS_SMB_MERCHANT_ID"]
api_key_id = os.environ["VAS_SMB_API_KEY_ID"]
{secret_lines}
base_url = os.environ.get("VAS_SMB_RUN_ENVIRONMENT")  # locked VAS host for the answered environment

body = {{
    "clientReferenceInformation": {{
        "code": "<ORDER_CODE_FROM_CODE_OR_ANSWER>"{python_partner}
    }},
    "processingInformation": {{"capture": "<CAPTURE_FROM_INVENTORY_SALE_TYPE>"}},
    "orderInformation": {{
        "amountDetails": {{
            "totalAmount": "<AMOUNT_FROM_INVENTORY_OR_ANSWER>",
            "currency": "<CURRENCY_FROM_INVENTORY_OR_ANSWER>",
        }},
    }},
}}

# POST f"{{base_url}}/pts/v2/payments" with JWT Authorization Bearer headers
# Do not print secret_key / P12 password.
```
""".strip()

    return f"""{header}

Language `{label}` is answered. Keep the payment body as placeholders only. Do not emit a silent Python or Node sample for this language.
Body placeholders:

- `clientReferenceInformation.code`: `<ORDER_CODE_FROM_CODE_OR_ANSWER>`
- `processingInformation.capture`: `<CAPTURE_FROM_INVENTORY_SALE_TYPE>`
- `orderInformation.amountDetails.totalAmount`: `<AMOUNT_FROM_INVENTORY_OR_ANSWER>`
- `orderInformation.amountDetails.currency`: `<CURRENCY_FROM_INVENTORY_OR_ANSWER>`
""".strip()


def _flex_session_template(language: str, jwt_form: str = "") -> str:
    lang = _coding_language_label(language)
    form = normalize_jwt_form(jwt_form)
    auth_note = _auth_env_notes(form)
    sdk_block = "\n\n" + official_sdk_resources(language) if form == "rest_sdk" else ""
    return f"""### flex_session ({lang} sketch — placeholders only)

Sandbox `POST /microform/v2/sessions` on `{ApiHosts.VAS_CAS}`.
Unified Checkout cannot do the job shown in the code. This start stays on Flex.
Required body fields: `targetOrigins` with an `https` origin, and `allowedCardNetworks` from the inventory or an answer.
Fill each value from the inventory or the user answer. Keep every merchant value as a placeholder until the inventory or the user supplied that value. Placeholders are not merchant facts.
Hosted checkout starts carry no card number.
{auth_note}
JWT headers: `content-type`, `host`, `Authorization: Bearer`.
MLE shapes: `encryptedRequest` and `encryptedResponse`. RSA is RSA-OAEP-256. Do not copy a crypto sample.
The browser loads Flex Microform fields from that session. Sign the session request with JWT.
Do not load `VAS.UnifiedCheckout` against a Flex session.
{sdk_block}
""".strip()


def _uc_session_template(language: str, jwt_form: str = "") -> str:
    lang = _coding_language_label(language)
    form = normalize_jwt_form(jwt_form)
    auth_note = _auth_env_notes(form)
    sdk_block = "\n\n" + official_sdk_resources(language) if form == "rest_sdk" else ""
    return f"""### uc_session ({lang} sketch — placeholders only)

Sandbox `POST /uc/v1/sessions` on `{ApiHosts.VAS_CAS}`.
Required body fields: `allowedPaymentTypes`, `country`, `locale`, amount, currency, and `https` `targetOrigins`. Omit `clientVersion` by default. An optional pin is MAJOR or MAJOR.MINOR only.
Fill each value from the inventory or the user answer. Keep every merchant value as a placeholder until the inventory or the user supplied that value. Placeholders are not merchant facts.
Hosted checkout starts carry no card number.
{auth_note}
JWT headers: `content-type`, `host`, `Authorization: Bearer`.
MLE shapes: `encryptedRequest` and `encryptedResponse`. RSA is RSA-OAEP-256. Do not copy a crypto sample.
The browser receives the capture context only. Sign the session request with JWT.
{sdk_block}
""".strip()


def _uc_browser_template() -> str:
    return """### uc_browser (placeholders only)

Load `clientLibrary` with `clientLibraryIntegrity` from the session. Call `VAS.UnifiedCheckout`.
Send the result to the server for confirmation. A browser event is not proof of payment.
Receipt route waits for server confirmation. Cancel route leaves the order unpaid.
A declined shopper can retry. A new session is required when the previous session expired.
""".strip()


def _payment_token_template(language: str, jwt_form: str = "") -> str:
    lang = _coding_language_label(language)
    form = normalize_jwt_form(jwt_form)
    auth_note = _auth_env_notes(form)
    sdk_block = "\n\n" + official_sdk_resources(language) if form == "rest_sdk" else ""
    return f"""### payment_token ({lang} sketch — placeholders only)

When the Unified Checkout session did not complete the sale, the server posts `POST /pts/v2/payments` with `tokenInformation.transientTokenJwt`.
`AUTH_CAPTURE` stays a sale: `processingInformation.capture` true.
Amount and currency come from the inventory or an answer. Keep those values as placeholders until then.
Placeholders are not merchant facts. Hosted checkout starts carry no card number.
No card number belongs in this start.
{auth_note}
{sdk_block}
""".strip()


def _partner_solution_template(language: str, partner: str = "") -> str:
    declined = partner == "no"
    unanswered = partner not in {"yes", "no"}
    if declined:
        return """### partner_solution_id

Partner integration was answered no. Do not add `clientReferenceInformation.partner.solutionId`.
Do not print attach JSON for a merchant path. OAuth stays out.
""".strip()
    if unanswered:
        return """### partner_solution_id

Ask whether this is a partner or technology-partner integration when the code and the answers do not show one.
Do not add `clientReferenceInformation.partner.solutionId` because a usual partner option exists.
OAuth stays out.
""".strip()
    return """### partner_solution_id

Include on payment (and related) requests when this is a partner or technology-partner integration:

```json
{
  "clientReferenceInformation": {
    "partner": {
      "solutionId": "<VAS_SMB_SOLUTION_ID>"
    }
  }
}
```

Keep `VAS_SMB_SOLUTION_ID` as a placeholder. Do not invent the value. OAuth stays out.
Also ensure JWT `v-c-merchant-id` / merchant claims target the **transacting merchant MID**,
not the portfolio org, when processing on behalf of a boarded merchant.
""".strip()


def _environment_switch_template() -> str:
    return f"""### environment_switch

```bash
# VAS Sandbox
export VAS_SMB_RUN_ENVIRONMENT={ApiHosts.VAS_CAS}
# use Sandbox MID + REST keys

# VAS Production
export VAS_SMB_RUN_ENVIRONMENT={ApiHosts.VAS_PRODUCTION}
# use Production MID + REST keys (never the Sandbox secret/P12)

# Authorize.Net XML hosts stay on the old integration being replaced:
# ANET Sandbox:    https://apitest.authorize.net/xml/v1/request.api
# ANET Production: https://api.authorize.net/xml/v1/request.api
# Do not point VAS REST at an Authorize.Net host, and do not point ANET XML at a VAS host.
# There is no dual run.
```

Keep two secret sets. Prove Sandbox, then cut over to Production.
""".strip()


def _render_locked_mapping(row: dict[str, Any]) -> list[str]:
    """Markdown block for one locked mapping, including depth fields."""
    anet = ", ".join(row.get("anet") or [])
    vas = row.get("vas_heading") or " or ".join(row.get("vas") or [])
    when = row.get("when_to_pick") or {}
    auth = row.get("auth_notes") or {}
    envs = row.get("environments") or {}
    hints = row.get("code_change_hints") or {}
    compass = ", ".join(f"`{c}`" for c in (row.get("compass_ids") or []))
    lines = [
        f"### {anet} → {vas}",
        f"- Mapping id: `{row.get('id')}`",
        f"- Destination id: `{row.get('destination_id') or ''}`" if row.get("destination_id") else "- Destination id: (from locked VAS product)",
        f"- Style: `{row.get('style')}`",
        f"- Notes: {row.get('notes')}",
        "",
        "#### When to pick which product",
        f"- Unified Checkout: {when.get('unified_checkout') or '(not specified)'}",
        f"- Flex: {when.get('flex') or '(not specified)'}",
        f"- Webhooks: {when.get('webhooks_required') or '(not specified)'}",
        "",
        "#### What ANET pieces go away",
    ]
    for item in row.get("anet_retired") or []:
        lines.append(f"- {item}")
    lines.extend(["", "#### What replaces them"])
    for item in row.get("replacements") or []:
        lines.append(f"- {item}")
    lines.extend(
        [
            "",
            "#### Auth (JWT)",
            f"- JWT: {auth.get('jwt') or '(not specified)'}",
            "",
            "#### Environments",
            f"- Sandbox: {envs.get('sandbox') or '(not specified)'}",
            f"- Production: {envs.get('production') or '(not specified)'}",
            "",
            "#### Code-change hints",
            f"- Hosted: {hints.get('hosted') or '(not specified)'}",
            f"- Custom: {hints.get('custom') or '(not specified)'}",
            "",
            "#### Do not duplicate",
            f"- {row.get('do_not_duplicate') or '(not specified)'}",
        ]
    )
    if compass:
        lines.extend(["", f"- Compass ids: {compass}"])
    if row.get("effort"):
        lines.append(f"- Effort (compass): `{row.get('effort')}`")
    return lines


def _match_product_mappings(
    rows: list[dict[str, Any]], needle: str
) -> list[dict[str, Any]]:
    hits: list[dict[str, Any]] = []
    for row in rows:
        anet_terms = [str(a).lower() for a in (row.get("anet") or [])]
        vas_terms = [str(v).lower() for v in (row.get("vas") or [])]
        extra = [str(row.get("id") or "").lower()]
        terms = anet_terms + vas_terms + extra
        if any(_term_matches(needle, t) for t in terms if t):
            hits.append(row)
    return hits


RESPONSE_NEXT_STEPS = (
    ("AUTHORIZED", "Approved. Fulfill the order; capture later if the request was auth-only."),
    ("PARTIAL_AUTHORIZED", "Only part of the amount was approved. Ask the customer how to pay the rest, or reverse the partial authorization."),
    ("DECLINED", "The customer tries another card or payment method, or contacts their bank. Do not keep retrying the same card."),
    ("AUTHORIZED_PENDING_REVIEW", f"Hold fulfillment. Review the order in the VAS SMB portal (Sandbox {PortalUrls.SANDBOX}, Production {PortalUrls.PRODUCTION}), then accept or reject it."),
    ("AUTHORIZED_RISK_DECLINED", "Fraud rules rejected the order after authorization. Do not fulfill it; review the rule result in the portal."),
    ("PENDING_AUTHENTICATION", "Run payer authentication (3-D Secure) for the cardholder, then continue the transaction."),
    ("INVALID_REQUEST", "Fix the request: a field is missing or invalid. This is not the customer's fault; do not ask for another card."),
    ("SERVER_ERROR", "System error or timeout. Check the payment status (transaction search or the payment id) before retrying, so the customer is not charged twice."),
)
_ECHECK_REASONS = {"DECLINED_CHECK", "BLACKLISTED_CUSTOMER", "SUSPENDED_ACCOUNT"}
_REQUEST_STATUSES = {"INVALID_REQUEST", "SERVER_ERROR"}
_MARKUP_NAMES = {"payerauthentication": "Payer Authentication", "decisionmanager": "Decision Manager"}


def _clean_response_message(text: str) -> str:
    """Strip [[markup]], keep the first paragraph, and undo hard line wraps."""

    def name(match: re.Match[str]) -> str:
        raw = match.group(1)
        return _MARKUP_NAMES.get(raw.lower(), re.sub(r"(?<=[a-z])(?=[A-Z])", " ", raw))

    first = re.split(r"\n\s*\n", text.strip(), maxsplit=1)[0]
    cleaned = re.sub(r"\[\[([A-Za-z0-9_]+)\]\]", name, first)
    return " ".join(cleaned.split())


def _group_response_rows(rows: list[dict[str, Any]]) -> list[tuple[str, list[dict[str, Any]]]]:
    card: list[dict[str, Any]] = []
    echeck: list[dict[str, Any]] = []
    request: list[dict[str, Any]] = []
    for row in rows:
        reason = str(row.get("reason") or "").upper()
        status = str(row.get("status") or "").upper()
        if reason in _ECHECK_REASONS or "echeck" in str(row.get("message") or "").lower():
            echeck.append(row)
        elif status in _REQUEST_STATUSES:
            request.append(row)
        else:
            card.append(row)
    groups = [("Card payments", card), ("eCheck payments", echeck), ("Request and system errors (any payment type)", request)]
    return [(label, group) for label, group in groups if group]


CONCEPT_REDIRECTS = {
    "customer profile": "cim",
    "customer profiles": "cim",
    "cim customer profile": "cim",
    "cim customer profiles": "cim",
    "cim profile": "cim",
    "cim profiles": "cim",
    "customer payment profile": "cim",
    "customerprofile": "cim",
    "createcustomerprofilerequest": "cim",
    "accept customer": "accept customer",
    "accept_customer": "accept customer",
    "gethostedprofilepagerequest": "accept customer",
    "subscription": "arb",
    "subscriptions": "arb",
    "recurring": "arb",
    "arbcreatesubscriptionrequest": "arb",
}
_TOKEN_REDIRECTS = {"cim": "CIM", "arb": "ARB", "sim": "SIM", "aim": "AIM", "dpm": "DPM"}
_REFUND_CONCEPTS = {
    "refund",
    "refunds",
    "refundtransaction",
    "refund transaction",
    "void",
    "voids",
    "voidtransaction",
    "void transaction",
    "refund or void",
    "credit",
}
_HTTP_SIGNATURE_CONCEPTS = {"http signature", "http_signature", "http-signature", "httpsignature", "signature auth"}


def _support_concept_reply(needle: str) -> str:
    """Concepts support asks about that are not product mappings: refunds and HTTP Signature."""
    if needle in _REFUND_CONCEPTS:
        lines = ["# ANET \u2192 VAS mapping results: refund and void (`refundTransaction`, `voidTransaction`)", ""]
        lines.extend(refund_branch_lines("Sandbox or Production", "{host}"))
        lines.extend(
            [
                f"- `{{host}}` is {ApiHosts.VAS_CAS} (Sandbox) or {ApiHosts.VAS_PRODUCTION} (Production).",
                "",
                "## Next MCP calls",
                "",
                "- `get_integration_flow` with flow `refund`",
                "- `get_api_sample` for `payment_refund` or `payment_void`",
                "- `troubleshoot_integration` with symptom `anet_refund_after_cutover`",
            ]
        )
        return "\n".join(lines).strip()
    if needle in _HTTP_SIGNATURE_CONCEPTS:
        lines = ["# ANET \u2192 VAS mapping results", ""]
        lines.extend(http_signature_answer_lines())
        lines.extend(["", "This guide uses JWT only. Ask which JWT form to use."])
        return "\n".join(lines).strip()
    return ""


_EXACT_ONLY_NEEDLES = {"api", "mle", "payment", "payments"}
_CIM_NEEDLES = {
    "cim",
    "tms",
    "customer profile",
    "customerpaymentprofile",
    "customer information manager",
}
_ARB_NEEDLES = {
    "arb",
    "rbs",
    "recurring billing",
    "automatic recurring billing",
    "subscription billing",
    "arb subscriptions",
}


def _split_companion_hits(
    needle: str, hits: list[dict[str, Any]]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    companions: list[dict[str, Any]] = []
    remaining: list[dict[str, Any]] = []
    cim_query = needle in _CIM_NEEDLES or needle.startswith("cim")
    arb_query = needle in _ARB_NEEDLES or needle.startswith("arb")
    for hit in hits:
        vas = str(hit.get("vas") or "").lower()
        anet = str(hit.get("anet") or "").lower()
        is_cim = "/tms/" in vas or vas.startswith("tms") or anet.startswith("customer")
        is_arb = "/rbs/" in vas or anet.startswith("arb")
        if (cim_query and is_cim) or (arb_query and is_arb):
            companions.append(hit)
        else:
            remaining.append(hit)
    return companions, remaining


def _term_matches(needle: str, term: str) -> bool:
    """Match concept queries without letting short tokens (e.g. sim) hit simple."""
    import re

    if not needle or not term:
        return False
    if needle == term:
        return True
    if needle in _EXACT_ONLY_NEEDLES:
        # Bare API / MLE must not ride whole-word containment inside longer names.
        return False
    # Prefer whole-word containment in either direction.
    if re.search(rf"(?<![a-z0-9]){re.escape(needle)}(?![a-z0-9])", term):
        return True
    if re.search(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])", needle):
        return True
    # Longer phrase containment (avoid 2–3 letter false friends).
    if len(needle) >= 4 and needle in term:
        return True
    if len(term) >= 4 and term in needle:
        return True
    return False

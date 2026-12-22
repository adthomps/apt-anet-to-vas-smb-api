"""Field maps, step flows, samples, and troubleshooting (guidance only)."""

from __future__ import annotations

import json
from typing import Any

from anet_vas_smb_mcp.prompts import errors
from anet_vas_smb_mcp.prompts.security import LOGGING_RULE
from anet_vas_smb_mcp.tools.catalog_endpoint import (
    get_catalog_endpoint as render_catalog_endpoint,
)
from anet_vas_smb_mcp.tools.inventory_tools import is_http_signature
from anet_vas_smb_mcp.utils.catalog import (
    known_catalog_endpoints,
    load_guidance_catalog,
    looks_like_catalog_endpoint,
)
from anet_vas_smb_mcp.utils.constants import ApiHosts
from anet_vas_smb_mcp.utils.redact import mask_text
from anet_vas_smb_mcp.utils.skill_gates import (
    conflict_stop_for_product,
    hosted_catalog_conflict,
    product_from_concept,
    start_refusal,
)
from anet_vas_smb_mcp.utils.triage import (
    OVERVIEW_KEYS,
    closest_names,
    http_signature_answer_lines,
    rank_topics,
    refund_branch_lines,
    topic_line,
)


class CoverageToolHandler:
    def get_catalog_endpoint(self, endpoint: str, answers: str = "", files: str = "") -> str:
        return render_catalog_endpoint(endpoint=endpoint, answers=answers, files=files)

    def get_field_map(self, anet_concept: str, files: str = "", answers: str = "") -> str:
        refusal = start_refusal()
        if refusal:
            return refusal
        product = product_from_concept(anet_concept)
        flex_lock = False
        dest = ""
        walk = ""
        if files.strip() or str(answers or "").strip():
            from anet_vas_smb_mcp.utils.destination import files_lock

            locked = files_lock(files, answers)
            if isinstance(locked, str):
                return locked
            dest = str(locked.get("dest") or "")
            walk = str(locked.get("product") or "")
            flex_lock = bool(locked.get("flex"))
        needle = anet_concept.strip().lower()
        if needle in {"flex", "microform", "flex fields"}:
            flex_lock = True
        if product and not flex_lock:
            conflict = conflict_stop_for_product(product)
            if conflict:
                return conflict
        catalog = load_guidance_catalog()
        maps: list[dict[str, Any]] = catalog.get("field_maps") or []
        if needle in {"flex", "microform", "flex fields"}:
            hits = [row for row in maps if str(row.get("id") or "") == "sim_dpm"]
        elif needle in {"payment", "payments"}:
            if dest in {"unified_checkout", "flex"}:
                hits = [row for row in maps if str(row.get("id") or "") == "sim_dpm"]
            elif dest == "pay_by_link":
                hits = [row for row in maps if str(row.get("id") or "") == "simple_checkout"]
            elif dest == "tms":
                hits = [row for row in maps if str(row.get("id") or "") == "cim"]
            else:
                hits = [row for row in maps if str(row.get("id") or "") == "aim_anet_api"]
        elif walk == "Simple Checkout" and needle in {"sim", "dpm", "accept hosted", "accept.js", "accept_js"}:
            hits = [row for row in maps if str(row.get("id") or "") == "simple_checkout"]
        else:
            hits = [row for row in maps if _map_hit(row, needle)]
        if not hits:
            known = [str(row.get("id")) for row in maps]
            return (
                f"No field map for `{mask_text(anet_concept)}`.\n\n"
                "Available field maps:\n"
                + "\n".join(f"- `{k}`" for k in known)
                + "\n\nName the Authorize.Net product the code shows, or finish the questionnaire. "
                "Do not start from `SIM` while the product is unidentified.\n\n"
                + errors.unknown_topic(anet_concept, known)
            )
        lines = ["# ANET → VAS field maps", ""]
        for row in hits:
            locked_text = str(row.get("locked") or "")
            if flex_lock:
                from anet_vas_smb_mcp.utils.destination import rewrite_flex_text

                locked_text = rewrite_flex_text(locked_text)
            lines.append(f"## `{row.get('id')}` — {locked_text}")
            dest_id = "flex" if flex_lock else row.get("destination_id")
            if dest_id:
                lines.append(f"- Destination id: `{dest_id}`")
                lines.append("- Destination is locked. Do not ask the merchant to pick.")
            if flex_lock:
                lines.append("- Flex session path: `POST /microform/v2/sessions`.")
                lines.append("- Unified Checkout cannot do the job shown in the code.")
            if row.get("pointer_only"):
                lines.append("")
                lines.append(
                    "Pointer only: do not duplicate `@visaacceptance/mcp` live "
                    "Invoicing / Pay by Link execution."
                )
            lines.extend(
                [
                    "",
                    "| ANET field / concept | VAS field / replacement | Notes |",
                    "|----------------------|-------------------------|-------|",
                ]
            )
            for item in row.get("rows") or []:
                vas = str(item.get("vas") or "")
                notes = str(item.get("notes") or "")
                if flex_lock:
                    from anet_vas_smb_mcp.utils.destination import rewrite_flex_text

                    vas = rewrite_flex_text(vas)
                    notes = rewrite_flex_text(notes)
                lines.append(
                    f"| `{item.get('anet')}` | {vas} | {notes} |"
                )
            lines.append("")
        lines.append(
            "Next: `get_integration_flow`, then `draft_integration_blueprint` → `suggest_code_changes`."
        )
        return "\n".join(lines).strip()

    def get_integration_flow(self, flow: str, environment: str = "sandbox", files: str = "", answers: str = "") -> str:
        catalog = load_guidance_catalog()
        env = _normalize_env(environment)
        if env is None:
            return errors.unknown_topic(environment, ["sandbox", "production", "live"])
        dest = ""
        walk = ""
        if files.strip() or str(answers or "").strip():
            from anet_vas_smb_mcp.utils.destination import files_lock

            locked = files_lock(files, answers)
            if isinstance(locked, str):
                return locked
            dest = str(locked.get("dest") or "")
            walk = str(locked.get("product") or "")
            requested = " ".join(flow.strip().lower().split()).replace("_", " ").replace("-", " ")
            if dest == "unified_checkout" and requested in {"flex", "flex token payment", "microform"}:
                return (
                    "# Flow refused\n\n"
                    "The locked destination is Unified Checkout. Flex is used only when "
                    "Unified Checkout cannot do the job shown in the code.\n"
                )
            if dest == "tms" and requested in {
                "flex",
                "flex token payment",
                "microform",
                "uc",
                "unified checkout",
                "uc capture complete",
                "payment",
                "payments",
            }:
                return (
                    "# Flow refused\n\n"
                    "The locked destination is TMS REST manage. Accept Customer has no payment action "
                    "and no Unified Checkout session.\n"
                )
            if dest == "flex":
                flow = "flex_token_payment"
        needle = " ".join(flow.strip().lower().split())
        spaced = needle.replace("_", " ").replace("-", " ")
        refund_branch = spaced in REFUND_FLOW_KEYS
        if refund_branch:
            needle = spaced = "refund"
        if needle in {"payment", "payments"}:
            if dest == "flex":
                needle = spaced = "flex_token_payment"
            elif dest == "unified_checkout":
                needle = spaced = "uc_capture_complete"
            elif dest == "pay_by_link":
                needle = spaced = "pay_by_link_pointer"
            elif dest == "tms":
                needle = spaced = "cim_to_tms"
        elif walk == "Simple Checkout" and needle in {"sim", "dpm", "accept hosted", "accept.js", "accept_js"}:
            needle = spaced = "pay_by_link_pointer"
        flows: list[dict[str, Any]] = catalog.get("flows") or []
        exact = [row for row in flows if needle == str(row.get("id") or "").lower()]
        alias_exact = [
            row
            for row in flows
            if {needle, spaced} & {str(a).lower() for a in (row.get("aliases") or [])}
        ]
        hits = (
            exact
            or alias_exact
            or [row for row in flows if _map_hit(row, needle)]
            or [row for row in flows if spaced != needle and _map_hit(row, spaced)]
        )
        if needle in {"payment", "payments"} and not exact and not alias_exact:
            hits = [row for row in flows if str(row.get("id") or "") == "custom_rest_payment_refund_void"]
        if not hits:
            known = [str(row.get("id")) for row in flows]
            names = known + [str(a) for row in flows for a in (row.get("aliases") or [])]
            closest = closest_names(needle, names, limit=5)
            reply = errors.unknown_topic(flow, known)
            if closest:
                reply += "\n\nClosest flow ids or aliases: " + ", ".join(f"`{n}`" for n in closest) + "."
            return reply
        host = _vas_host(catalog, env)
        hostname = str(host).replace("https://", "")
        env_label = "Production" if env == "production" else "Sandbox"
        lines = [
            f"# Integration flow ({env_label})",
            "",
            f"- Environment: {env_label} (`{env}`)",
            f"- VAS host: `{host}`",
            "- Guidance only. This MCP does not execute live charges.",
            "",
        ]
        if refund_branch:
            lines.extend(refund_branch_lines(env_label, str(host)))
        for row in hits:
            lines.append(f"## {row.get('title')} (`{row.get('id')}`)")
            lines.append(f"- Style: `{row.get('style')}`")
            locked_for = row.get("locked_for") or []
            if locked_for:
                lines.append("- Locked for: " + ", ".join(str(item) for item in locked_for))
            if row.get("destination_id"):
                lines.append(f"- Destination id: `{row.get('destination_id')}`")
            if row.get("pointer_only"):
                lines.append(
                    "- Pointer only: do not duplicate `@visaacceptance/mcp` for live Invoicing / Pay by Link."
                )
            lines.append("")
            for idx, step in enumerate(row.get("steps") or [], start=1):
                lines.append(
                    f"{idx}. {_render_env_text(str(step), env, str(host), hostname, env_label)}"
                )
            lines.append("")
        lines.append(
            "Next: `get_auth_guidance`, `get_api_sample`, then `draft_integration_blueprint` → `suggest_code_changes`."
        )
        return "\n".join(lines).strip()

    def get_api_sample(self, sample_id: str, environment: str = "sandbox") -> str:
        refusal = start_refusal()
        if refusal:
            return refusal
        needle_gate = sample_id.strip().lower()
        if "uc" in needle_gate or "unified" in needle_gate:
            hosted_conflict = hosted_catalog_conflict()
            if hosted_conflict:
                return hosted_conflict
        catalog = load_guidance_catalog()
        env = _normalize_env(environment)
        if env is None:
            return errors.unknown_topic(environment, ["sandbox", "production", "live"])
        needle = sample_id.strip().lower()
        product_samples = {
            "sim": "uc_session",
            "dpm": "uc_session",
            "sim and dpm": "uc_session",
            "accept.js": "uc_session",
            "accept_js": "uc_session",
            "acceptjs": "uc_session",
            "accept ui": "uc_session",
            "accept hosted": "uc_session",
            "accept_hosted": "uc_session",
            "flex": "flex_session",
            "microform": "flex_session",
            "aim": "payment_sale",
            "simple checkout": "pay_by_link_pointer",
            "simple_checkout": "pay_by_link_pointer",
            "accept customer": "tms_customer",
            "accept_customer": "tms_customer",
        }
        samples: list[dict[str, Any]] = catalog.get("samples") or []
        mapped_sample = product_samples.get(needle) or product_samples.get(needle.replace("_", " "))
        hit = next(
            (row for row in samples if needle == str(row.get("id") or "").lower()),
            None,
        )
        if hit is None and mapped_sample:
            hit = next((row for row in samples if row.get("id") == mapped_sample), None)
        if hit is None:
            alias_exact = [
                row
                for row in samples
                if needle in {str(a).lower() for a in (row.get("aliases") or [])}
            ]
            if needle in {"payment", "payments"}:
                hit = next((row for row in samples if row.get("id") == "payment_sale"), None)
            elif alias_exact:
                hit = alias_exact[0]
            else:
                hit = next((row for row in samples if _map_hit(row, needle)), None)
        if hit is None:
            known = [str(row.get("id")) for row in samples]
            if looks_like_catalog_endpoint(sample_id):
                known = known_catalog_endpoints()
            return errors.unknown_topic(sample_id, known)
        host = _vas_host(catalog, env)
        hostname = str(host).replace("https://", "")
        env_label = "Production" if env == "production" else "Sandbox"
        lines = [
            f"# API sample: {hit.get('title')}",
            "",
            f"- Sample id: `{hit.get('id')}`",
            f"- Environment: {env_label} (`{env}`) — VAS host `{host}`",
            f"- `{hit.get('method')} {host}{hit.get('path')}`",
            "- Placeholders only. No secrets. Guidance MCP does not send this request.",
            "- Placeholders are not merchant facts. Fill values from inventory or answers. Do not copy a sample amount, currency, bill-to, origin, date, or test card into a replacement.",
            "",
        ]
        headers = hit.get("request_headers")
        if headers:
            rendered = json.loads(json.dumps(headers))
            if "host" in rendered:
                rendered["host"] = hostname
            if isinstance(rendered.get("authorization"), str):
                pass
            lines.append("## Headers")
            lines.append("```json")
            lines.append(json.dumps(rendered, indent=2))
            lines.append("```")
            lines.append("")
        if hit.get("jwt_header"):
            lines.append("## JWT header (placeholder)")
            lines.append("```json")
            lines.append(json.dumps(hit.get("jwt_header"), indent=2))
            lines.append("```")
            lines.append("")
        if hit.get("jwt_claims"):
            claims = json.loads(json.dumps(hit.get("jwt_claims")))
            if "request-host" in claims:
                claims["request-host"] = hostname
            lines.append("## JWT claims (placeholder)")
            lines.append("```json")
            lines.append(json.dumps(claims, indent=2))
            lines.append("```")
            lines.append("")
        if hit.get("request") is not None:
            lines.append("## Request body")
            lines.append("```json")
            lines.append(json.dumps(hit.get("request"), indent=2))
            lines.append("```")
            lines.append("")
        lines.append("## Response notes")
        lines.append(
            _render_env_text(
                str(hit.get("response_notes") or ""),
                env,
                str(host),
                hostname,
                env_label,
            )
        )
        if "pointer" in str(hit.get("id")):
            lines.append("")
            lines.append(
                "Do not duplicate `@visaacceptance/mcp` live Invoicing / Pay by Link execution."
            )
        return "\n".join(lines).strip()

    def troubleshoot_integration(
        self,
        symptom: str,
        environment: str = "sandbox",
        auth_mode: str = "both",
    ) -> str:
        catalog = load_guidance_catalog()
        env = _normalize_env(environment)
        if env is None:
            return errors.unknown_topic(environment, ["sandbox", "production", "live"])
        auth_key = auth_mode.strip().lower() or "jwt"
        jwt_aliases = {
            "jwt",
            "p12",
            "certificate",
            "shared_secret",
            "rest_sdk",
            "both",
            "overview",
            "",
        }
        http_signature_asked = is_http_signature(auth_key)
        if not http_signature_asked and auth_key not in jwt_aliases:
            return errors.unknown_topic(
                auth_mode, ["jwt", "p12", "shared_secret", "rest_sdk"]
            )
        auth_key = "jwt"
        rows: list[dict[str, Any]] = catalog.get("troubleshooting") or []
        plain = " ".join(symptom.strip().lower().split())
        if plain in OVERVIEW_KEYS:
            hits = rows
            candidates: list[dict[str, Any]] = []
        else:
            ranked = rank_topics(symptom, rows)
            hits = [ranked[0][1]] if ranked else []
            candidates = [row for _score, row in ranked[1:4]]
        if not hits and http_signature_asked:
            hits = [row for row in rows if row.get("id") == "jwt_auth_requested"]
        host = _vas_host(catalog, env)
        env_label = "Production" if env == "production" else "Sandbox"
        lines = [
            "# Integration troubleshooting",
            "",
            f"- Environment: {env_label} (`{env}`) \u2014 VAS host `{host}`",
            f"- Auth mode in scope: `{auth_key}`",
            "- Guidance only. No live API calls and no secret values.",
            "",
        ]
        if http_signature_asked:
            lines.extend(http_signature_answer_lines())
            lines.append("")
        if not hits:
            lines.extend(
                [
                    "## No matching topic",
                    "",
                    "The symptom text did not match a troubleshooting topic. It is not repeated here.",
                    "Pick a topic id and call `troubleshoot_integration` again with that id:",
                    "",
                ]
            )
            lines.extend(topic_line(row) for row in rows)
            lines.append("- `overview`: every topic at once.")
            lines.append("")
            lines.append(LOGGING_RULE)
            return "\n".join(lines).strip()
        if len(hits) == 1 and plain not in OVERVIEW_KEYS:
            lines.append(f"Best match: `{hits[0].get('id')}`. Other candidate topics, if any, are listed below; they are not the best match.")
            lines.append("")
        for row in hits:
            lines.append(f"## {row.get('title')} (`{row.get('id')}`)")
            if row.get("description"):
                lines.append(f"- {row.get('description')}")
            symptoms = row.get("symptoms") or []
            if symptoms:
                lines.append("- Symptoms: " + "; ".join(symptoms))
            lines.append("")
            for check in row.get("checks") or []:
                lines.append(f"- {check}")
            lines.append(f"- Fix: {row.get('fix')}")
            docs = row.get("docs") or []
            if docs:
                lines.append("- Official docs: " + ", ".join(str(url) for url in docs))
            lines.append("")
        if candidates:
            lines.append("## Other candidate topics")
            lines.append("")
            lines.extend(topic_line(row) for row in candidates)
            lines.append("")
        lines.append(LOGGING_RULE)
        lines.append("")
        lines.append(
            "JWT reminder: `exp` is Unix seconds and cannot exceed two minutes after `iat`; "
            "digest is a JWT claim and must match the body. This guide uses JWT only."
        )
        lines.append("")
        lines.append("Related: `get_auth_guidance`, `get_api_sample`, `get_environment_guide`.")
        return "\n".join(lines).strip()

    def render_auth_implementation(self, mode: str = "jwt") -> str:
        catalog = load_guidance_catalog()
        impl = catalog.get("auth_implementation") or {}
        mode_key = mode.strip().lower() or "jwt"
        blocks = ["# Auth implementation guidance (no secret values)", ""]
        if mode_key in {
            "overview",
            "both",
            "all",
            "",
            "jwt",
            "p12",
            "certificate",
            "shared_secret",
            "rest_sdk",
            "http_signature",
            "signature",
        }:
            if mode_key in {"http_signature", "signature", "both"}:
                blocks.append("This guide uses JWT only. Ask which JWT form to use.")
                blocks.append("")
            blocks.extend(_render_jwt_impl(impl.get("jwt") or {}))
            return "\n".join(blocks).strip()
        return ""


REFUND_FLOW_KEYS = {
    "refund",
    "refunds",
    "void",
    "voids",
    "refund void",
    "refund or void",
    "refund and void",
    "refundtransaction",
    "voidtransaction",
}


def _render_jwt_impl(item: dict[str, Any]) -> list[str]:
    hosts = item.get("hosts") or {}
    lines = [
        "## JWT implementation",
        "",
        f"- Required headers: {', '.join(f'`{h}`' for h in (item.get('required_headers') or []))}",
        f"- JWT header: {', '.join(item.get('jwt_header') or [])}",
        f"- Current claims: {', '.join(item.get('claims_current') or [])}",
        f"- Digest: {item.get('digest')}",
        f"- Clock skew: {item.get('clock_skew')}",
        f"- Forms: {'; '.join(item.get('forms') or [])}",
        f"- MLE: {item.get('mle')}",
        f"- Legacy note: {item.get('legacy_note')}",
        f"- VAS Sandbox: `{hosts.get('sandbox')}`",
        f"- VAS production: `{hosts.get('production')}`",
        "- Common 401 causes:",
    ]
    for cause in item.get("common_401") or []:
        lines.append(f"  - {cause}")
    return lines


def _render_env_text(
    text: str,
    env: str,
    host: str,
    hostname: str,
    env_label: str,
) -> str:
    """Substitute environment placeholders and drop the other host from this draft."""
    rendered = (
        text.replace("{host}", host)
        .replace("{hostname}", hostname)
        .replace("{env_label}", env_label)
    )
    sandbox_host = ApiHosts.VAS_CAS
    production_host = ApiHosts.VAS_PRODUCTION
    if env == "production":
        rendered = rendered.replace(sandbox_host, production_host)
        rendered = rendered.replace(ApiHosts.VAS_CAS_HOSTNAME, ApiHosts.VAS_PRODUCTION_HOSTNAME)
    else:
        rendered = rendered.replace(production_host, sandbox_host)
        rendered = rendered.replace(ApiHosts.VAS_PRODUCTION_HOSTNAME, ApiHosts.VAS_CAS_HOSTNAME)
    return rendered


def _vas_host(catalog: dict[str, Any], env: str) -> str:
    hosts = catalog.get("hosts") or {}
    if env == "production":
        return str(hosts.get("vas_production") or hosts.get("production") or ApiHosts.VAS_PRODUCTION)
    return str(hosts.get("sandbox") or hosts.get("vas_cas") or ApiHosts.VAS_CAS)


def _normalize_env(environment: str) -> str | None:
    key = environment.strip().lower() or "sandbox"
    if key in {"sandbox", "cas", "test"}:
        return "sandbox"
    if key in {"production", "live", "prod"}:
        return "production"
    return None


def _map_hit(row: dict[str, Any], needle: str) -> bool:
    import re

    if not needle:
        return False
    aliases = [str(a).lower() for a in (row.get("aliases") or [])]
    ident = str(row.get("id") or "").lower()
    title = str(row.get("title") or row.get("locked") or "").lower()
    if needle == ident or needle in aliases:
        return True
    terms = aliases + [ident.replace("_", " "), title]
    for term in terms:
        if not term:
            continue
        if re.search(rf"(?<![a-z0-9]){re.escape(needle)}(?![a-z0-9])", term):
            return True
        if len(needle) >= 4 and re.search(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])", needle):
            return True
    return False

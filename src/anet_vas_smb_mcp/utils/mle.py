"""Per-endpoint MLE applicability from the official table, with guide locks."""

from __future__ import annotations

import re
from typing import Any

from anet_vas_smb_mcp.utils.catalog import load_guidance_catalog
from anet_vas_smb_mcp.utils.constants import PortalUrls
from anet_vas_smb_mcp.utils.redact import mask_text

OFFICIAL_VALUES = ("Mandatory", "Optional", "N/A", "Not Enabled", "unconfirmed")
REQUEST_NA_METHODS = {"GET", "DELETE"}
_PATH_TOKEN = re.compile(r"\{[^}]+\}|<[^>]+>")
_METHOD_PATH = re.compile(
    r"^(GET|POST|PUT|PATCH|DELETE)\s+(/[^\s]+)$",
    re.IGNORECASE,
)


def mle_catalog() -> dict[str, Any]:
    return dict(load_guidance_catalog().get("mle") or {})


def endpoint_rows() -> list[dict[str, Any]]:
    rows = mle_catalog().get("endpoints") or []
    return [row for row in rows if isinstance(row, dict)]


def known_endpoint_names() -> list[str]:
    names: list[str] = []
    seen: set[str] = set()
    for row in endpoint_rows():
        label = f"{row.get('method')} {row.get('path')}"
        if label not in seen:
            names.append(label)
            seen.add(label)
        for alias in row.get("aliases") or []:
            text = str(alias)
            if text not in seen:
                names.append(text)
                seen.add(text)
    return names


def normalize_path(path: str) -> str:
    text = str(path or "").strip()
    if not text:
        return ""
    if not text.startswith("/"):
        text = "/" + text
    text = text.split("?", 1)[0].rstrip("/") or "/"
    return _PATH_TOKEN.sub("{}", text).lower()


def apply_guide_action(method: str, official: str, direction: str) -> tuple[str, str]:
    """Apply Optional-is-required and the GET/DELETE, Not Enabled, and unconfirmed locks."""
    method_key = str(method or "").strip().upper()
    official_key = str(official or "").strip() or "unconfirmed"
    if official_key not in OFFICIAL_VALUES:
        official_key = "unconfirmed"
    if official_key == "unconfirmed":
        return (
            "unconfirmed",
            "The official MLE table did not list this path. Wait. Do not guess Optional or Mandatory.",
        )
    if direction == "request" and method_key in REQUEST_NA_METHODS:
        return (
            "N/A",
            "GET and DELETE request MLE stays N/A.",
        )
    if official_key == "Mandatory":
        verb = "Encrypt the request" if direction == "request" else "Decrypt the response"
        return ("mandatory", f"{verb}. Official value is Mandatory.")
    if official_key == "Optional":
        verb = "Encrypt the request" if direction == "request" else "Decrypt the response"
        return (
            "required by this guide",
            f"{verb}. Official Optional is required ahead of March 1, 2027.",
        )
    if official_key == "Not Enabled":
        return ("Not Enabled", "Not Enabled stays Not Enabled.")
    if official_key == "N/A":
        return ("N/A", "Official MLE value is N/A.")
    return (
        "unconfirmed",
        "The official MLE table did not list this path. Wait. Do not guess Optional or Mandatory.",
    )


def applicability_for_row(row: dict[str, Any]) -> dict[str, Any]:
    method = str(row.get("method") or "").upper()
    official_request = str(row.get("official_request") or "unconfirmed")
    official_response = str(row.get("official_response") or "unconfirmed")
    request_action, request_note = apply_guide_action(method, official_request, "request")
    response_action, response_note = apply_guide_action(method, official_response, "response")
    return {
        "product": row.get("product"),
        "method": method,
        "path": row.get("path"),
        "official_request": official_request,
        "official_response": official_response,
        "guide_request": request_action,
        "guide_response": response_action,
        "request_note": request_note,
        "response_note": response_note,
        "unconfirmed": official_request == "unconfirmed" or official_response == "unconfirmed",
        "webhook_event_mle": bool(row.get("webhook_event_mle")),
    }


def resolve_endpoint(endpoint: str) -> dict[str, Any] | None:
    needle = str(endpoint or "").strip()
    if not needle:
        return None
    if re.search(r"boarding|/boarding/", needle, re.I):
        return None
    rows = endpoint_rows()
    lowered = needle.lower()
    for row in rows:
        aliases = [str(item).lower() for item in (row.get("aliases") or [])]
        label = f"{str(row.get('method') or '').upper()} {row.get('path')}"
        if lowered == label.lower() or lowered in aliases:
            return row
    method = ""
    path = needle
    match = _METHOD_PATH.match(needle)
    if match:
        method = match.group(1).upper()
        path = match.group(2)
    path_key = normalize_path(path)
    hits = [
        row
        for row in rows
        if normalize_path(str(row.get("path") or "")) == path_key
        and (not method or str(row.get("method") or "").upper() == method)
    ]
    if not hits:
        for row in rows:
            for alias in row.get("aliases") or []:
                alias_text = str(alias)
                alias_match = _METHOD_PATH.match(alias_text)
                alias_path = alias_match.group(2) if alias_match else alias_text
                if normalize_path(alias_path) == path_key and (
                    not method or (alias_match and alias_match.group(1).upper() == method)
                ):
                    hits.append(row)
                    break
    if len(hits) == 1:
        return hits[0]
    if hits:
        methods = sorted({str(row.get("method") or "").upper() for row in hits})
        if method and method in methods:
            same = [row for row in hits if str(row.get("method") or "").upper() == method]
            if len(same) == 1:
                return same[0]
        return {"ambiguous": True, "hits": hits, "methods": methods}
    return None


def mle_for_catalog_endpoint(method_path: str) -> dict[str, Any] | None:
    row = resolve_endpoint(method_path)
    if not row or row.get("ambiguous"):
        return None
    return applicability_for_row(row)


def catalog_apis_with_mle(apis: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rendered: list[dict[str, Any]] = []
    for api in apis:
        item = dict(api)
        endpoints = []
        for key in api.get("key_endpoints") or []:
            mle = mle_for_catalog_endpoint(str(key))
            endpoints.append({"endpoint": key, "mle": mle})
        item["endpoint_mle"] = endpoints
        rendered.append(item)
    return rendered


def render_mle_reply(endpoint: str) -> str:
    catalog = mle_catalog()
    needle = str(endpoint or "").strip()
    if not needle:
        return (
            "Pass a catalog endpoint this MCP already names, such as "
            "`POST /uc/v1/sessions` or `uc_session`.\n\nKnown catalog endpoints:\n"
            + "\n".join(f"- `{name}`" for name in known_endpoint_names())
        )
    resolved = resolve_endpoint(needle)
    if resolved is None:
        known = known_endpoint_names()
        return (
            f"Unknown catalog endpoint `{mask_text(endpoint)}`.\n\n"
            "This MCP does not invent a path. Known catalog endpoints:\n"
            + "\n".join(f"- `{name}`" for name in known)
        )
    if resolved.get("ambiguous"):
        methods = ", ".join(f"`{item}`" for item in (resolved.get("methods") or []))
        return (
            f"`{mask_text(endpoint)}` matches more than one catalog method. "
            f"Pass the method with the path. Methods: {methods}."
        )
    info = applicability_for_row(resolved)
    source = catalog.get("source") or {}
    keys = catalog.get("keys") or {}
    lines = [
        f"# Catalog endpoint MLE: `{info['method']} {info['path']}`",
        "",
        "This reply is per-endpoint MLE applicability. Field and model detail stays on a later catalog call.",
        "Guidance only. This MCP does not send a payment and does not copy a crypto sample.",
        "",
        f"- Product: `{info.get('product')}`",
        f"- Official request MLE: `{info['official_request']}`",
        f"- Official response MLE: `{info['official_response']}`",
        f"- This guide's request action: `{info['guide_request']}`",
        f"- This guide's response action: `{info['guide_response']}`",
        f"- Request note: {info['request_note']}",
        f"- Response note: {info['response_note']}",
        "",
        "## Locks",
        "",
        f"- {catalog.get('rule')}",
        "- Mandatory stays mandatory.",
        "- GET and DELETE request MLE stays N/A. Response still follows the row.",
        "- Not Enabled stays Not Enabled.",
        "- Unconfirmed means the official table did not list the path, and the client waits.",
        "",
        "## Keys and shapes",
        "",
        f"- Request shape: `{list((catalog.get('request_body') or {}).keys())[0] if catalog.get('request_body') else 'encryptedRequest'}`",
        f"- Response shape: `{list((catalog.get('response_body') or {}).keys())[0] if catalog.get('response_body') else 'encryptedResponse'}`",
        f"- RSA: `{catalog.get('rsa')}` only",
        f"- Request encryption key: {keys.get('request')}",
        f"- Response MLE key: {keys.get('response')}",
        f"- JWT signing key: {keys.get('signing')}",
        "- Do not copy a JWE construction, a key-extraction command, or an SDK crypto sample.",
        "",
        "## Official pages",
        "",
        f"- MLE table: {source.get('table_url')}",
        f"- Table label: {source.get('table_label')}",
        f"- Confirmed: `{source.get('confirmed')}`",
        f"- REST MLE setup: {source.get('setup_url')}",
        f"- VAS hub: {source.get('vas_hub')}",
        f"- VAS SMB hub: {source.get('smb_hub')}",
        f"- Create Sandbox keys on `{PortalUrls.SANDBOX}`. Create Production keys on `{PortalUrls.PRODUCTION}`.",
        "- Do not send SMB users to a Business Center URL, even when an official page still prints one.",
    ]
    if info.get("webhook_event_mle") or str(info.get("path") or "").startswith(
        "/notification-subscriptions/"
    ):
        lines.extend(
            [
                "",
                "## Webhook MLE",
                "",
                f"- {catalog.get('webhook_mle')}",
                f"- Webhook MLE page: {source.get('webhook_mle_url')}",
                f"- Subscription certificate page: {source.get('webhook_certificate_url')}",
                "- Webhook subscribe request and response MLE stay unconfirmed until the official table lists those paths.",
            ]
        )
    if info.get("unconfirmed"):
        lines.extend(
            [
                "",
                "## Wait",
                "",
                "- Official request or response MLE is unconfirmed. Do not treat this path as Optional or Mandatory.",
            ]
        )
    return "\n".join(lines).strip()


def replacement_treats_optional_mle_as_unused(blob: str) -> bool:
    lowered = blob.lower()
    if "treat optional" in lowered and "as required" in lowered:
        return False
    needles = (
        "with or without mle",
        "skip mle",
        "mle is optional",
        "optional mle is unused",
        "do not use mle",
        "don't use mle",
        "mle not required",
        "leave optional mle unused",
    )
    return any(item in lowered for item in needles)


def destination_requires_mle(blob: str, answers: dict[str, Any] | None = None) -> bool:
    lowered = blob.lower()
    dest = str((answers or {}).get("destination") or "").lower()
    if "unified checkout" in dest or "/uc/v1/sessions" in lowered or "unified checkout" in lowered:
        return True
    if "/pts/v2/payments" in lowered or dest in {"direct custom api rest", "aim", "payments"}:
        return True
    return False


def destination_is_unified_checkout(blob: str, answers: dict[str, Any] | None = None) -> bool:
    lowered = blob.lower()
    dest = str((answers or {}).get("destination") or "").lower()
    return (
        "unified checkout" in dest
        or "/uc/v1/sessions" in lowered
        or "unified checkout" in lowered
    )

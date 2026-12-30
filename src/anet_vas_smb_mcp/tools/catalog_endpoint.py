"""Catalog endpoint field detail. Facts stay in the catalog. Merchant values stay unanswered until inventory or answers supply them."""

from __future__ import annotations

import re
from typing import Any

from anet_vas_smb_mcp.domain.destination import destination_id
from anet_vas_smb_mcp.domain.detection import (
    _detect_product,
    mixed_tree_products,
    mixed_tree_reply,
)
from anet_vas_smb_mcp.domain.facts import _collect_facts
from anet_vas_smb_mcp.domain.parsing import _parse_answers, _parse_files
from anet_vas_smb_mcp.prompts import errors
from anet_vas_smb_mcp.utils.catalog import load_api_catalog, load_catalog_endpoints
from anet_vas_smb_mcp.utils.constants import ApiHosts
from anet_vas_smb_mcp.utils.mle import (
    applicability_for_row,
    mle_catalog,
    resolve_endpoint,
)
from anet_vas_smb_mcp.utils.questionnaire import (
    claim_conflict,
    claim_conflict_reply,
    walk_product,
)
from anet_vas_smb_mcp.utils.ready_answers import (
    answer_status,
    normalize_answer_set,
    normalize_client_version,
    normalize_locale,
    normalize_origin,
    ready_lines,
)
from anet_vas_smb_mcp.utils.redact import mask_text
from anet_vas_smb_mcp.utils.skill_gates import (
    conflict_stop_for_product,
    hosted_catalog_conflict,
    start_refusal,
)

PATH_TEMPLATE = re.compile(r"\{[^}]+\}")
BOARDING = re.compile(r"boarding|/boarding/", re.I)


def get_catalog_endpoint(endpoint: str, answers: str = "", files: str = "") -> str:
    refusal = start_refusal()
    if refusal:
        return refusal
    catalog = load_catalog_endpoints()
    api_catalog = load_api_catalog()
    hubs = catalog.get("official_hubs") or (api_catalog.get("docs") or {})
    rows: list[dict[str, Any]] = list(catalog.get("endpoints") or [])
    known = _known_names(rows)
    needle = (endpoint or "").strip()
    if not needle:
        return _unknown("", known, "Pass a catalog path or sample id this MCP already names.")
    if BOARDING.search(needle):
        return (
            "# Catalog endpoint refused\n\n"
            "Boarding and account setup are out of this guide.\n\n"
            + errors.unknown_topic(endpoint, known)
        )
    answer_map = _parse_answers(answers)
    if isinstance(answer_map, str):
        return answer_map
    if not files.strip():
        missing_lock = _unlocked_catalog_refusal(needle)
        if missing_lock:
            return missing_lock
    facts: dict[str, Any] = {}
    if files.strip():
        parsed = _parse_files(files)
        if isinstance(parsed, str):
            return parsed
        usable = [item for item in parsed if not item.get("refused")]
        if not usable:
            return (
                "# Catalog endpoint refused\n\n"
                "The MCP does not read secret files. Pass source excerpts.\n"
            )
        facts = _collect_facts(usable)
        mixed = mixed_tree_products(facts)
        if mixed:
            return mixed_tree_reply(mixed, facts)
        product, _evidence, _missing = _detect_product(facts, "")
        facts["code_product"] = product
        claimed_conflict = claim_conflict(product, answer_map)
        if claimed_conflict:
            return claim_conflict_reply(product, claimed_conflict)
        product = walk_product(product, answer_map)
        dest = destination_id(product, facts, answers=answer_map)
        if not dest and _destination_catalog_request(needle):
            return (
                "# Catalog endpoint refused\n\n"
                "The payment product is not identified. Do not look up a Unified Checkout, Flex, "
                "Pay by Link, or Payments catalog path while destination is none."
            )
        conflict = conflict_stop_for_product(product) if product not in {"unidentified", ""} else ""
        if conflict and dest != "flex":
            return conflict
        rewritten = _rewrite_path_for_product(needle, product, rows, facts, answer_map)
        if rewritten:
            needle = rewritten
    elif answer_map:
        product = walk_product("unidentified", answer_map)
        dest = destination_id(product, facts, answers=answer_map)
        rewritten = _rewrite_path_for_product(needle, product, rows, facts, answer_map) if dest else ""
        if rewritten:
            needle = rewritten
    lowered_needle = needle.lower()
    if "uc" in lowered_needle or "unified checkout" in lowered_needle or "/uc/" in lowered_needle:
        hosted_conflict = hosted_catalog_conflict()
        if hosted_conflict:
            return hosted_conflict
    resolved = _resolve(needle, rows, answer_map, facts)
    if isinstance(resolved, str):
        return resolved
    return _render(resolved, catalog, hubs, answer_map, facts)


def _flex_catalog_request(needle: str) -> bool:
    lowered = needle.strip().lower()
    return any(
        token in lowered
        for token in (
            "/microform/",
            "flex_session",
            "microform_session",
            "microform",
            "flex session",
        )
    )


def _ambiguous_payments_path(needle: str) -> bool:
    lowered = " ".join(needle.strip().lower().split())
    return lowered in {
        "post /pts/v2/payments",
        "/pts/v2/payments",
        "pts/v2/payments",
    }


def _unlocked_catalog_refusal(needle: str) -> str:
    if _flex_catalog_request(needle):
        return (
            "# Catalog endpoint refused\n\n"
            "Pass `files` or `scan_id` before a Flex catalog lookup. Flex is used only when "
            "the locked destination allows it. Do not ask the merchant to pick destination.\n"
        )
    if _ambiguous_payments_path(needle):
        return (
            "# Catalog endpoint refused\n\n"
            "Pass `files` or `scan_id` before looking up `POST /pts/v2/payments`. "
            "The lock names the body. Do not ask the merchant to pick destination.\n"
        )
    return ""


def _destination_catalog_request(needle: str) -> bool:
    lowered = needle.strip().lower()
    return any(
        token in lowered
        for token in (
            "/uc/",
            "uc_session",
            "unified checkout",
            "/microform/",
            "flex_session",
            "microform",
            "/ipl/",
            "pay_by_link",
            "pay by link",
            "/pts/v2/payments",
            "payment_sale",
            "payment_token",
            "/tms/",
            "tms_customer",
        )
    )


def _rewrite_path_for_product(
    needle: str,
    product: str,
    rows: list[dict[str, Any]],
    facts: dict[str, Any] | None = None,
    answers: dict[str, Any] | None = None,
) -> str:
    """Rewrite a path that disagrees with the identified product. Empty means keep the request."""
    lowered = needle.strip().lower()
    dest = destination_id(product, facts, answers=answers)
    uc_request = "/uc/" in lowered or "uc_session" in lowered or "unified checkout" in lowered
    flex_request = "/microform/" in lowered or "flex_session" in lowered or "microform" in lowered
    link_request = "/ipl/" in lowered or "pay_by_link" in lowered or "pay by link" in lowered
    rest_request = "/pts/v2/payments" in lowered or "payment_sale" in lowered
    token_request = "payment_token" in lowered
    if dest == "rest_api" and (
        uc_request or link_request or flex_request or token_request or rest_request
    ):
        return "payment_sale"
    if dest == "pay_by_link" and (uc_request or rest_request or flex_request or token_request):
        return "pay_by_link_pointer"
    if dest == "unified_checkout" and (link_request or flex_request or rest_request):
        return "uc_session"
    if dest == "flex" and (uc_request or link_request or rest_request or token_request):
        return "microform_session"
    if dest == "webhooks" and uc_request:
        return "webhook_subscribe"
    tms_request = "/tms/" in lowered or lowered.startswith("tms_")
    if dest == "tms" and (uc_request or rest_request or flex_request or link_request or token_request):
        return "tms_customer"
    if dest == "tms" and tms_request:
        return ""
    return ""


def _known_names(rows: list[dict[str, Any]]) -> list[str]:
    names: list[str] = []
    for row in rows:
        ident = str(row.get("id") or "")
        method = str(row.get("method") or "")
        path = str(row.get("path") or "")
        if ident:
            names.append(ident)
        if method and path:
            names.append(f"{method} {path}")
    return names


def _unknown(topic: str, known: list[str], extra: str = "") -> str:
    lines = [errors.unknown_topic(topic, known)]
    if extra:
        lines.extend(["", extra])
    lines.extend(["", "Known catalog endpoints this guide already names:"])
    for name in known:
        lines.append(f"- `{name}`")
    lines.append("")
    lines.append("Do not invent a path.")
    return "\n".join(lines).strip()


def _normalize(value: str) -> str:
    text = value.strip().strip("`").lower()
    text = text.replace(ApiHosts.VAS_CAS, "").replace(ApiHosts.VAS_PRODUCTION, "")
    text = re.sub(r"\s+", " ", text)
    return text


def _path_key(method: str, path: str) -> str:
    cleaned = PATH_TEMPLATE.sub("{}", path.strip())
    cleaned = cleaned.replace("<customer_token_id>", "{}").replace("<CUSTOMER_TOKEN_ID>", "{}")
    return f"{method.strip().upper()} {cleaned}"


def _resolve(
    needle: str,
    rows: list[dict[str, Any]],
    answers: dict[str, Any],
    facts: dict[str, Any],
) -> dict[str, Any] | str:
    key = _normalize(needle)
    exact: list[dict[str, Any]] = []
    for row in rows:
        aliases = [_normalize(str(item)) for item in (row.get("aliases") or [])]
        ident = _normalize(str(row.get("id") or ""))
        method_path = _normalize(f"{row.get('method')} {row.get('path')}")
        templated = _normalize(_path_key(str(row.get("method") or ""), str(row.get("path") or "")))
        sample_ids = [_normalize(str(item)) for item in (row.get("sample_ids") or [])]
        candidates = {ident, method_path, templated, _normalize(str(row.get("path") or "")), *aliases, *sample_ids}
        request_key = _normalize(_path_key(*_split_method_path(key))) if " " in key else key
        if key in candidates or request_key in {templated, method_path}:
            exact.append(row)
            continue
        if key == _normalize(str(row.get("path") or "")):
            exact.append(row)
    unique: list[dict[str, Any]] = []
    seen: set[str] = set()
    for row in exact:
        ident = str(row.get("id") or "")
        if ident not in seen:
            unique.append(row)
            seen.add(ident)
    if not unique:
        return _unknown(needle, _known_names(rows), "Unknown catalog endpoint. This reply does not invent a path.")
    if len(unique) == 1:
        return unique[0]
    chosen = _disambiguate(unique, answers, facts)
    if chosen is not None:
        return chosen
    options = ", ".join(f"`{row.get('id')}` ({row.get('method')} {row.get('path')})" for row in unique)
    return (
        f"Catalog path `{mask_text(needle)}` matches more than one named endpoint: {options}.\n\n"
        "Pass the sample id or endpoint id. This reply does not choose a body from silence."
    )


def _split_method_path(value: str) -> tuple[str, str]:
    parts = value.split(" ", 1)
    if len(parts) == 2 and parts[0].upper() in {"GET", "POST", "PUT", "PATCH", "DELETE"}:
        return parts[0], parts[1]
    return "", value


def _disambiguate(
    rows: list[dict[str, Any]],
    answers: dict[str, Any],
    facts: dict[str, Any],
) -> dict[str, Any] | None:
    ids = {str(row.get("id") or "") for row in rows}
    payment_ids = {"payment_sale", "payment_token", "echeck_debit"}
    if ids <= payment_ids or ids == payment_ids:
        shape = str(
            answers.get("payment_shape")
            or answers.get("catalog_endpoint")
            or answers.get("endpoint")
            or ""
        ).strip().lower()
        aliases = {
            "sale": "payment_sale",
            "card": "payment_sale",
            "aim": "payment_sale",
            "payment_sale": "payment_sale",
            "token": "payment_token",
            "transient token": "payment_token",
            "payment_token": "payment_token",
            "echeck": "echeck_debit",
            "ach": "echeck_debit",
            "echeck_debit": "echeck_debit",
        }
        if shape in aliases:
            wanted = aliases[shape]
            return next((row for row in rows if row.get("id") == wanted), None)
        destination = str(answers.get("destination") or "").strip().lower()
        if "unified checkout" in destination or destination in {"uc", "unified_checkout"}:
            return next((row for row in rows if row.get("id") == "payment_token"), None)
        blob = str(facts.get("blob") or "").lower()
        product = str(facts.get("code_product") or "")
        if "createTransactionRequest".lower() in blob or str(facts.get("x_type") or "") or product in {
            "AIM",
            "ANET API",
        }:
            if re.search(r"\becheck\b|\bach\b|routing", blob):
                return next((row for row in rows if row.get("id") == "echeck_debit"), None)
            if product in {"AIM", "ANET API"} or "x_tran_key" in blob or "createtransactionrequest" in blob:
                return next((row for row in rows if row.get("id") == "payment_sale"), None)
            if "x_fp_hash" in blob:
                return next((row for row in rows if row.get("id") == "payment_token"), None)
            return next((row for row in rows if row.get("id") == "payment_sale"), None)
    return None


def _render(
    row: dict[str, Any],
    catalog: dict[str, Any],
    hubs: dict[str, Any],
    answers: dict[str, Any],
    facts: dict[str, Any],
) -> str:
    source = row.get("source") or {}
    required = _required_properties(row, answers, facts)
    optional = list(row.get("optional") or [])
    path_params = list(row.get("path_params") or [])
    questions: list[str] = []
    lines = [
        f"# Catalog endpoint: {row.get('title')}",
        "",
        f"- Endpoint id: `{row.get('id')}`",
        f"- Method: `{row.get('method')}`",
        f"- Path: `{row.get('path')}`",
        f"- Locked destination: {row.get('locked_destination')}",
        "- Guidance only. This MCP does not send a payment.",
        "- A sample, a usual option, and silence are not merchant facts.",
        "",
        "## Source stamp",
        "",
        f"- Official URL: {source.get('official_url')}",
        f"- Confirmed on: {source.get('confirmed_on') or catalog.get('confirmed_on')}",
    ]
    for extra in source.get("also") or []:
        lines.append(f"- Also cited: {extra}")
    lines.extend(
        [
            "- Official hubs:",
            f"  - Authorize.Net: {hubs.get('authorize_net')}",
            f"  - VAS: {hubs.get('vas')}",
            f"  - VAS SMB: {hubs.get('vas_smb')}",
            f"- Compass: {catalog.get('compass_note')}",
            "",
        ]
    )
    if row.get("pointer_only"):
        lines.append("Pointer only. Draft the move. Live Pay by Link create stays on `@visaacceptance/mcp`.")
        lines.append("")
        from anet_vas_smb_mcp.tools.ops_deliverables import pointer_handoff

        handoff = pointer_handoff("Pay by Link")
        if handoff:
            lines.append(handoff.rstrip())
            lines.append("")
    if row.get("field_status") == "unconfirmed" or row.get("unconfirmed_notes"):
        lines.extend(
            [
                "## Unconfirmed",
                "",
                str(row.get("unconfirmed_notes") or "Required and optional properties are unconfirmed. Wait."),
                "Do not copy a CyberSource SDK model dump to fill the gap.",
                "",
            ]
        )
        questions.append("Wait until the official page confirms these properties.")
    for note in row.get("lock_notes") or []:
        lines.append(f"- Lock: {note}")
    if row.get("lock_notes"):
        lines.append("")
    lines.extend(_mle_section(row))
    if row.get("response_notes"):
        lines.extend(["## Response", "", str(row.get("response_notes")), ""])
    if path_params:
        lines.extend(["## Path parameters", ""])
        for item in path_params:
            lines.append(_property_line(item, answers, facts, questions, required_block=True))
        lines.append("")
    lines.extend(["## Required properties", ""])
    if required:
        for item in required:
            lines.append(_property_line(item, answers, facts, questions, required_block=True))
    elif row.get("field_status") != "unconfirmed":
        lines.append("- None listed as always required on the official page.")
        if row.get("ask_when_empty"):
            questions.append(str(row.get("ask_when_empty")))
    else:
        lines.append("- Unconfirmed. Wait.")
    lines.extend(["", "## Optional properties this move uses", ""])
    if optional:
        for item in optional:
            lines.append(_property_line(item, answers, facts, questions, required_block=False))
    else:
        lines.append("- None listed.")
    models = row.get("nested_models") or []
    lines.extend(["", "## Nested models", ""])
    if models:
        for model in models:
            lines.append(f"- `{model}`")
    else:
        lines.append("- None needed beyond the properties above.")
    origin = _stringify(_lookup_answer(answers, ["origin", "targetOrigins", "https_origin"]))
    if origin:
        origin_status, _origin_value = normalize_origin(origin)
        if origin_status == "invalid":
            questions.append(
                "targetOrigins must use https, a hostname not an IP, https://localhost, or a changing public https origin runtime rule. "
                "Do not copy http://localhost:8080. What exact https origin should the session use?"
            )
    locale = _stringify(_lookup_answer(answers, ["locale"]))
    if locale and normalize_locale(locale)[0] != "ok":
        questions.append(
            "That answer is not a locale tag. Confirm a locale tag such as en_US. Do not store the language word."
        )
    if row.get("id") == "uc_session":
        version = _stringify(_lookup_answer(answers, ["client_version", "clientVersion"]))
        version_status, version_value = normalize_client_version(version)
        if version_status == "invalid":
            questions.append(
                "clientVersion pin must be MAJOR or MAJOR.MINOR. Free-text such as exclude is not a pin. Omit is the default."
            )
        elif version_status == "omit":
            lines.append("- clientVersion: omit by default. Optional pin is MAJOR or MAJOR.MINOR only.")
    webhook_url = _stringify(
        _lookup_answer(answers, ["webhook_url", "webhookUrl", "health_check_url", "healthCheckUrl"])
    )
    if webhook_url and not webhook_url.startswith("https://"):
        questions.append("Webhook URLs must use https. What exact https URL should this subscription use?")
    ready = not questions and row.get("field_status") != "unconfirmed" and not normalize_answer_set(answers)["invalid"]
    lines.extend(["", "## Merchant values", ""])
    lines.append("Each property is marked `from inventory`, `from answer`, `ask`, or `placeholder`.")
    lines.append("Placeholders are not merchant facts.")
    lines.extend(["", "## Open questions", ""])
    if questions:
        for question in _unique(questions):
            lines.append(f"- {question}")
        lines.append("")
        lines.append("Ask and wait. The reply is not ready for a coding start while a required merchant value is open.")
    else:
        lines.append("- No open merchant questions for this endpoint from the inventory and the answers.")
    lines.extend(
        [
            "",
            f"- Ready for coding start: `{'yes' if ready else 'no'}`",
        ]
    )
    lines.extend(ready_lines(answers, facts))
    lines.extend(
        [
            "",
            "Next: `get_integration_flow`, then `get_api_sample` for the placeholder shape. `get_field_map` stays the ANET-to-VAS map.",
        ]
    )
    return "\n".join(lines).strip()


def _required_properties(
    row: dict[str, Any],
    answers: dict[str, Any],
    facts: dict[str, Any],
) -> list[dict[str, Any]]:
    if row.get("id") == "payment_sale":
        sale_type = _sale_type(answers, facts)
        if sale_type in {"AUTH_ONLY", "AUTHONLY", "AUTHORIZATION"}:
            return list(row.get("required_auth") or [])
        return list(row.get("required_sale") or row.get("required") or [])
    return list(row.get("required") or [])


def _sale_type(answers: dict[str, Any], facts: dict[str, Any]) -> str:
    for key in ("sale_type", "x_type", "transactionType"):
        value = answers.get(key)
        if value:
            return str(value).strip().upper().replace(" ", "_")
    return str(facts.get("x_type") or "").strip().upper()


def _mle_section(row: dict[str, Any]) -> list[str]:
    method = str(row.get("method") or "")
    path = str(row.get("path") or "")
    label = f"{method} {path}".strip()
    resolved = resolve_endpoint(label) or resolve_endpoint(str(row.get("id") or ""))
    if not resolved or resolved.get("ambiguous"):
        return [
            "## MLE applicability",
            "",
            "- Unconfirmed for this catalog path. Wait. Do not guess Optional or Mandatory.",
            "- Name `encryptedRequest`, `encryptedResponse`, and RSA-OAEP-256. Do not copy crypto samples.",
            "",
        ]
    info = applicability_for_row(resolved)
    catalog = mle_catalog()
    return [
        "## MLE applicability",
        "",
        f"- Official request MLE: `{info['official_request']}`",
        f"- Official response MLE: `{info['official_response']}`",
        f"- This guide's request action: `{info['guide_request']}`",
        f"- This guide's response action: `{info['guide_response']}`",
        f"- Request note: {info['request_note']}",
        f"- Response note: {info['response_note']}",
        f"- Request shape: `encryptedRequest`. Response shape: `encryptedResponse`. RSA: `{catalog.get('rsa') or 'RSA-OAEP-256'}` only.",
        "- Do not copy a crypto sample.",
        "",
    ]


_SENSITIVE_KEYS = {
    "card_number",
    "cardnumber",
    "number",
    "pan",
    "security_code",
    "securitycode",
    "cvv",
    "cvv2",
    "cvc",
    "account_number",
    "accountnumber",
    "routing_number",
    "routingnumber",
    "x_card_num",
    "x_card_code",
}


def _is_sensitive_property(item: dict[str, Any]) -> bool:
    names = [
        str(item.get("name") or ""),
        str(item.get("merchant_key") or ""),
        *[str(key) for key in (item.get("answer_keys") or [])],
        *[str(key) for key in (item.get("inventory_keys") or [])],
    ]
    joined = " ".join(names).lower()
    if any(token in joined for token in ("card.number", "cardnumber", "securitycode", "security_code", "cvv", "pan", "accountnumber", "routingnumber", "account_number", "routing_number")):
        return True
    for key in names:
        if key.strip().lower() in _SENSITIVE_KEYS:
            return True
    return False


def _property_line(
    item: dict[str, Any],
    answers: dict[str, Any],
    facts: dict[str, Any],
    questions: list[str],
    *,
    required_block: bool,
) -> str:
    name = str(item.get("name") or "")
    requirement = str(item.get("requirement") or ("required" if required_block else "optional"))
    source, value, question = _value_source(item, answers, facts)
    bits = [f"- `{name}` — {requirement}; value: `{source}`"]
    if value and not _is_sensitive_property(item):
        bits.append(f" `{value}`")
    elif value and _is_sensitive_property(item):
        bits.append(" (supplied; value not printed)")
    notes = str(item.get("notes") or "")
    if notes:
        bits.append(f". {notes}")
    if item.get("confirmed") is False:
        bits.append(". Unconfirmed. Wait.")
        questions.append(f"`{name}` is unconfirmed. Wait.")
    if question and (required_block or item.get("ask")):
        questions.append(question)
    return "".join(bits)


def _value_source(
    item: dict[str, Any],
    answers: dict[str, Any],
    facts: dict[str, Any],
) -> tuple[str, str, str]:
    if not item.get("merchant"):
        constant = str(item.get("placeholder") or "")
        if constant and not constant.startswith("<"):
            return "placeholder", constant, ""
        if constant:
            return "placeholder", constant, ""
        return "placeholder", "", ""
    inventory_value = _inventory_value(item, facts)
    if inventory_value:
        return "from inventory", inventory_value, ""
    answer_value = _lookup_answer(answers, list(item.get("answer_keys") or []))
    if answer_value:
        if item.get("merchant_key") == "capture" or str(item.get("name")) == "processingInformation.capture":
            mapped = _capture_flag(_stringify(answer_value))
            return "from answer", mapped or _stringify(answer_value), ""
        merchant_key = str(item.get("merchant_key") or item.get("name") or "")
        if merchant_key in {"locale", "origin", "clientVersion"} or str(item.get("name")) in {
            "locale",
            "targetOrigins",
            "clientVersion",
        }:
            key = "locale" if "locale" in merchant_key or str(item.get("name")) == "locale" else (
                "origin" if str(item.get("name")) == "targetOrigins" or merchant_key == "origin" else "client_version"
            )
            ok, stored = answer_status(key, answer_value)
            if not ok:
                ask = str(item.get("ask") or "")
                return "ask", "", ask or "That answer is not a normalized value."
            return "from answer", stored, ""
        return "from answer", _stringify(answer_value), ""
    placeholder = str(item.get("placeholder") or "")
    ask = str(item.get("ask") or "")
    if ask:
        return "ask", placeholder, ask
    if placeholder:
        return "placeholder", placeholder, ""
    return "placeholder", "", ""


def _inventory_value(item: dict[str, Any], facts: dict[str, Any]) -> str:
    keys = list(item.get("inventory_keys") or [])
    values = facts.get("values") or {}
    for key in keys:
        if key == "amount" and facts.get("amount") and facts.get("amount_mode") != "dynamic":
            return str(facts.get("amount"))
        if key == "currency" and facts.get("currency"):
            return str(facts.get("currency"))
        if key == "x_type" and facts.get("x_type"):
            if str(item.get("name")) == "processingInformation.capture":
                return _capture_flag(str(facts.get("x_type"))) or str(facts.get("x_type"))
            return str(facts.get("x_type"))
        if key == "x_invoice_num" and values.get("x_invoice_num"):
            return str(values.get("x_invoice_num"))
        if key in facts and facts.get(key):
            return str(facts.get(key))
        if key in values and values.get(key):
            return str(values.get(key))
    return ""


def _capture_flag(value: str) -> str:
    key = value.strip().upper().replace(" ", "_")
    if key in {"AUTH_CAPTURE", "AUTHCAPTURE", "SALE", "TRUE", "CAPTURE"}:
        return "true"
    if key in {"AUTH_ONLY", "AUTHONLY", "AUTHORIZATION", "FALSE"}:
        return "false"
    return ""


def _stringify(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        return ", ".join(str(item) for item in value)
    return str(value).strip()


def _lookup_answer(answers: dict[str, Any], keys: list[str]) -> Any:
    lowered = {str(key).strip().lower(): answers[key] for key in answers}
    for key in keys:
        if key in answers and _stringify(answers[key]):
            return answers[key]
        found = lowered.get(key.lower())
        if found is not None and _stringify(found):
            return found
    return ""


def _unique(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        if item and item not in seen:
            seen.add(item)
            out.append(item)
    return out

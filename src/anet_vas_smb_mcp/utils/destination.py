"""Locked destinations for Authorize.Net → VAS SMB moves.

Hosted and card-on-page shapes lock to Unified Checkout. Flex is used only
when the scanned code shows a job Unified Checkout cannot do. Destination
is never a merchant pick.
"""

from __future__ import annotations

from typing import Any

from anet_vas_smb_mcp.utils.catalog import (
    load_api_catalog,
    load_guidance_catalog,
    load_move_catalog,
)
from anet_vas_smb_mcp.utils.skill_files import read_skill_text

UC_ID = "unified_checkout"
FLEX_ID = "flex"
TMS_ID = "tms"
UC_LABEL = "Unified Checkout"
FLEX_LABEL = "Flex"
TMS_LOCK_TEXT = (
    "TMS REST manage of stored customers and payment instruments. "
    "Add, edit, change, and delete. No payment action."
)
REPORTING_ID = "reporting"
REPORTING_LOCK_TEXT = (
    "Reporting REST. Map each shown Authorize.Net reporting method to the related VAS REST call. "
    "Payments REST is not the destination."
)

HOSTED_UC_PRODUCTS = frozenset(
    {
        "SIM",
        "DPM",
        "SIM and DPM",
        "Accept Hosted",
        "Accept.js",
    }
)

UC_LOCK_TEXT = (
    "Unified Checkout. Flex only when Unified Checkout cannot do the job shown in the code."
)
FLEX_FALLBACK_TEXT = (
    "Flex. Unified Checkout cannot do the job shown in the code."
)

# Labelled user answer that Unified Checkout cannot do the job. A code comment
# or excerpt phrase never flips the destination.
UC_CANNOT_ANSWER_ID = "uc_cannot"
_UC_CANNOT_YES = {
    "yes",
    "y",
    "true",
    "unified checkout cannot",
    "uc cannot",
    "cannot use unified checkout",
}


def is_hosted_uc_product(product: str) -> bool:
    return str(product or "").strip() in HOSTED_UC_PRODUCTS


def uc_cannot_reason(
    facts: dict[str, Any] | None = None,
    blob: str = "",
    answers: dict[str, Any] | None = None,
) -> str:
    """Return a reason only when the user gave the labelled ``uc_cannot`` answer.

    ``blob`` is ignored. A code comment that says Unified Checkout cannot do
    the job does not change the destination.
    """
    del blob  # scanned text is not a destination signal
    answer_map = answers if answers is not None else (facts or {}).get("answers") or {}
    if not isinstance(answer_map, dict):
        return ""
    value = str(answer_map.get(UC_CANNOT_ANSWER_ID) or "").strip().lower()
    if value in _UC_CANNOT_YES:
        return (
            "The user answered `uc_cannot=yes`: Unified Checkout cannot do this job. "
            "This answer is a user claim, not a code signal."
        )
    return ""


def rewrite_flex_text(text: str) -> str:
    """Keep Flex as the capture path. Leave Unified Checkout cannot-reason wording."""
    value = str(text or "")
    value = value.replace("Unified Checkout cannot", "\x00UC_CANNOT\x00")
    value = value.replace("unified checkout cannot", "\x00uc_cannot\x00")
    value = value.replace("Unified Checkout", "Flex")
    value = value.replace("unified_checkout", "flex")
    value = value.replace("/uc/v1/sessions", "/microform/v2/sessions")
    value = value.replace("VAS.UnifiedCheckout", "Flex Microform")
    value = value.replace("clientLibraryIntegrity", "Flex field integrity")
    value = value.replace("clientLibrary", "Flex Microform")
    value = value.replace("\x00UC_CANNOT\x00", "Unified Checkout cannot")
    value = value.replace("\x00uc_cannot\x00", "unified checkout cannot")
    return value


def files_lock(files: str = "", answers: str = "") -> dict[str, Any] | str:
    """Walk product and locked destination from excerpts and answers.

    Claims stay user claims. Empty files return unidentified with no destination.
    """
    result: dict[str, Any] = {
        "product": "unidentified",
        "code_product": "unidentified",
        "dest": "",
        "facts": {},
        "answers": {},
        "flex": False,
    }
    from anet_vas_smb_mcp.tools.inventory_tools import (
        _collect_facts,
        _detect_product,
        _parse_answers,
        _parse_files,
    )
    from anet_vas_smb_mcp.utils.questionnaire import walk_product

    answer_map = _parse_answers(answers) if str(answers or "").strip() else {}
    if isinstance(answer_map, str):
        return answer_map
    result["answers"] = answer_map
    if not str(files or "").strip():
        walk = walk_product("unidentified", answer_map)
        result["product"] = walk
        result["dest"] = destination_id(walk, {}, answers=answer_map)
        result["flex"] = result["dest"] == FLEX_ID
        return result
    parsed = _parse_files(files)
    if isinstance(parsed, str):
        return parsed
    usable = [item for item in parsed if not item.get("refused")]
    if not usable:
        return result
    facts = _collect_facts(usable)
    from anet_vas_smb_mcp.tools.inventory_tools import mixed_tree_products

    mixed = mixed_tree_products(facts)
    if mixed:
        from anet_vas_smb_mcp.tools.inventory_tools import mixed_tree_reply

        return mixed_tree_reply(mixed)
    code_product, _evidence, _missing = _detect_product(facts, "")
    facts["code_product"] = code_product
    walk = walk_product(code_product, answer_map)
    dest_product = walk if walk != "unidentified" else code_product
    dest = destination_id(dest_product, facts, answers=answer_map)
    result.update(
        {
            "product": dest_product,
            "code_product": code_product,
            "dest": dest,
            "facts": facts,
            "flex": dest == FLEX_ID,
        }
    )
    return result


def destination_id(
    product: str,
    facts: dict[str, Any] | None = None,
    blob: str = "",
    answers: dict[str, Any] | None = None,
) -> str:
    if is_hosted_uc_product(product):
        if uc_cannot_reason(facts, blob, answers):
            return FLEX_ID
        return UC_ID
    found = {
        "AIM": "rest_api",
        "ANET API": "rest_api",
        "Simple Checkout": "pay_by_link",
        "Invoicing": "invoicing",
        "Silent Post": "webhooks",
        "Relay Response": UC_ID,
        "Accept Customer": TMS_ID,
        "Reporting": REPORTING_ID,
    }.get(str(product or "").strip(), "")
    if found:
        return found
    soap_dest = soap_destination(facts, blob)
    if soap_dest is not None:
        return soap_dest
    if answers:
        from anet_vas_smb_mcp.utils.questionnaire import lock_for_claim

        return lock_for_claim(answers)
    return ""


def locked_destination(
    product: str,
    facts: dict[str, Any] | None = None,
    blob: str = "",
    answers: dict[str, Any] | None = None,
) -> str:
    dest = destination_id(product, facts, blob, answers)
    if str(product or "").strip() == "Relay Response":
        return (
            "Unified Checkout and/or Webhooks. Flex only when Unified Checkout "
            "cannot do the job shown in the code."
        )
    if dest == FLEX_ID:
        reason = uc_cannot_reason(facts, blob, answers)
        return f"{FLEX_FALLBACK_TEXT} {reason}".strip()
    if dest == UC_ID:
        return UC_LOCK_TEXT
    if dest == TMS_ID:
        return TMS_LOCK_TEXT
    return {
        "rest_api": "Direct custom API REST.",
        "pay_by_link": "Pay by Link.",
        "invoicing": "Invoicing.",
        "webhooks": "Webhooks.",
        "tms": TMS_LOCK_TEXT,
        "reporting": REPORTING_LOCK_TEXT,
        "subscriptions": "Subscriptions REST.",
    }.get(dest, "Unidentified. Do not invent a destination.")


def soap_destination(facts: dict[str, Any] | None = None, blob: str = "") -> str | None:
    """SOAP CIM, ARB, and reporting keep REST destinations. SOAP charge stays unidentified."""
    text = blob or str((facts or {}).get("code_blob") or (facts or {}).get("blob") or "")
    if not text:
        return None
    from anet_vas_smb_mcp.tools.inventory_tools import (
        REPORTING_CALLS,
        SOAP_CHARGE,
        SOAP_ENDPOINT,
    )

    if not SOAP_ENDPOINT.search(text):
        return None
    if SOAP_CHARGE.search(text):
        return ""
    if REPORTING_CALLS.search(text):
        return REPORTING_ID
    if re_search_arb(text):
        return "subscriptions"
    if re_search_cim(text):
        return TMS_ID
    return None


def re_search_arb(text: str) -> bool:
    import re

    return bool(re.search(r"ARB[A-Za-z]*Subscription|Automated? Recurring Billing", text, re.I))


def re_search_cim(text: str) -> bool:
    import re

    return bool(re.search(r"customer_?(?:payment_?)?profile|CreateCustomerProfile|Customer Information Manager", text, re.I))


def destination_id_from_text(text: str) -> str:
    lowered = str(text or "").lower()
    if not lowered.strip():
        return ""
    if "pay by link" in lowered:
        return "pay_by_link"
    if "invoicing" in lowered and "unified checkout" not in lowered:
        return "invoicing"
    if "direct custom api" in lowered or "matching rest" in lowered:
        return "rest_api"
    if "reporting rest" in lowered or (
        "reporting" in lowered and "payments rest is not" in lowered
    ):
        return REPORTING_ID
    if "tms rest" in lowered or "tms manage" in lowered or (
        "tms" in lowered and "unified checkout" not in lowered and "direct custom" not in lowered
    ):
        return TMS_ID
    if "webhook" in lowered and "unified checkout" not in lowered:
        return "webhooks"
    # Prefer the locked primary. Dual "UC or Flex" peer wording is Flex-tied
    # only when Unified Checkout is absent.
    if "unified checkout" in lowered or "unified_checkout" in lowered:
        return UC_ID
    if "flex" in lowered or "microform" in lowered:
        return FLEX_ID
    return ""


def _fit_id(capabilities: list[Any] | None) -> str:
    values = [str(item).strip().lower() for item in (capabilities or []) if str(item).strip()]
    if not values:
        return ""
    if UC_ID in values and FLEX_ID in values:
        return "unified_checkout_or_flex"
    return values[0]


def destination_surfaces(
    product: str,
    facts: dict[str, Any] | None = None,
    answers: dict[str, Any] | None = None,
) -> dict[str, str]:
    """Return one destination id per peer surface for a detected product."""
    key = str(product or "").strip()
    expected = destination_id(key, facts, answers=answers)
    surfaces: dict[str, str] = {
        "inventory": expected,
    }
    api = load_api_catalog()
    mapping_id = ""
    mapping_text = ""
    for row in api.get("product_mappings") or []:
        names = [str(item) for item in (row.get("anet") or [])]
        token_names = {item.lower().replace(" ", "_").replace(".", "_") for item in names}
        key_token = key.lower().replace(" ", "_").replace(".", "_")
        if key in names or key_token in token_names or (key == "SIM and DPM" and ("SIM" in names or "DPM" in names)):
            mapping_id = str(row.get("destination_id") or "")
            vas = row.get("vas_heading") or " or ".join(row.get("vas") or [])
            mapping_text = str(vas)
            break
    surfaces["map"] = mapping_id or destination_id_from_text(mapping_text)
    if expected == FLEX_ID:
        surfaces["map"] = FLEX_ID

    guidance = load_guidance_catalog()
    field_id = ""
    field_text = ""
    needle = key.lower()
    for row in guidance.get("field_maps") or []:
        aliases = [str(item).lower() for item in (row.get("aliases") or [])]
        ident = str(row.get("id") or "").lower()
        alias_tokens = {item.replace(" ", "_").replace(".", "_") for item in aliases}
        if needle == ident or needle in aliases or needle.replace(" ", "_") in alias_tokens or (
            key in HOSTED_UC_PRODUCTS and ident == "sim_dpm"
        ):
            field_id = str(row.get("destination_id") or "")
            field_text = str(row.get("locked") or "")
            break
    surfaces["field_map"] = field_id or destination_id_from_text(field_text)
    if expected == FLEX_ID:
        surfaces["field_map"] = FLEX_ID

    fit = ((load_move_catalog().get("vas_smb_package") or {}).get("product_fit") or {})
    surfaces["catalog"] = _fit_id(fit.get(key) if key != "SIM and DPM" else fit.get("SIM and DPM") or fit.get("DPM"))
    if expected == FLEX_ID:
        surfaces["catalog"] = FLEX_ID
    if expected == REPORTING_ID:
        surfaces["catalog"] = REPORTING_ID

    skill = read_skill_text()
    hosted = read_skill_text("references/hosted-checkout.md")
    companions = read_skill_text("references/companions.md")
    skill_blob = f"{skill}\n{hosted}"
    if key == "Reporting":
        companion_blob = f"{skill}\n{companions}".lower()
        surfaces["skill"] = (
            REPORTING_ID
            if "reporting rest" in companion_blob or "related vas reporting rest" in companion_blob
            else destination_id_from_text(companion_blob)
        )
    elif key == "Accept Customer":
        companion_blob = f"{skill}\n{companions}".lower()
        surfaces["skill"] = (
            TMS_ID
            if "tms rest" in companion_blob and "accept customer" in companion_blob
            else destination_id_from_text(companion_blob)
        )
    elif is_hosted_uc_product(key) or key == "Relay Response":
        surfaces["skill"] = (
            UC_ID
            if "unified checkout" in skill_blob.lower()
            and "flex only when unified checkout cannot" in skill_blob.lower()
            else destination_id_from_text(skill_blob)
        )
        if expected == FLEX_ID:
            surfaces["skill"] = FLEX_ID
    flow_id = {
        "SIM": "uc_capture_complete",
        "DPM": "uc_capture_complete",
        "SIM and DPM": "uc_capture_complete",
        "Accept Hosted": "uc_capture_complete",
        "Accept.js": "uc_capture_complete",
        "Relay Response": "uc_capture_complete",
        "AIM": "custom_rest_payment_refund_void",
        "ANET API": "custom_rest_payment_refund_void",
        "Simple Checkout": "pay_by_link_pointer",
        "Silent Post": "webhook_subscribe_verify",
        "Accept Customer": "cim_to_tms",
        "Reporting": "reporting_transaction_search",
    }.get(key, "")
    if expected == FLEX_ID:
        flow_id = "flex_token_payment"
    if flow_id:
        for row in guidance.get("flows") or []:
            if row.get("id") == flow_id:
                surfaces["flow"] = str(row.get("destination_id") or "") or destination_id_from_text(
                    str(row.get("title") or "") + " " + " ".join(row.get("locked_for") or [])
                )
                break
        if "flow" not in surfaces:
            surfaces["flow"] = "(missing)"
    catalog_rows = {
        "unified_checkout": "uc_session",
        "rest_api": "payment_sale",
        "pay_by_link": "pay_by_link_pointer",
        "webhooks": "webhook_subscribe",
        "flex": "flex_session",
        "tms": "tms_customer",
        "reporting": "tss_search",
    }
    from anet_vas_smb_mcp.utils.catalog import load_catalog_endpoints

    wanted = catalog_rows.get(expected, "")
    if wanted:
        found_catalog = ""
        for row in load_catalog_endpoints().get("endpoints") or []:
            catalog_aliases = {str(item) for item in (row.get("aliases") or [])}
            if row.get("id") == wanted or wanted in catalog_aliases:
                found_catalog = str(row.get("destination_id") or expected)
                break
        surfaces["catalog_endpoint"] = found_catalog or "(missing)"
    return surfaces


def destination_conflict(
    product: str,
    facts: dict[str, Any] | None = None,
    answers: dict[str, Any] | None = None,
) -> list[tuple[str, str]]:
    """Return disagreeing (surface, destination_id) pairs, or empty when they agree."""
    if not str(product or "").strip() or str(product).strip() == "unidentified":
        return []
    surfaces = destination_surfaces(product, facts, answers)
    expected = destination_id(product, facts, answers=answers)
    if not expected:
        return []
    disagreements: list[tuple[str, str]] = []
    for name, found in surfaces.items():
        if not found:
            disagreements.append((name, found or "(missing)"))
            continue
        if found != expected:
            disagreements.append((name, found))
    return disagreements


def conflict_reply(
    product: str,
    disagreements: list[tuple[str, str]],
    facts: dict[str, Any] | None = None,
    answers: dict[str, Any] | None = None,
) -> str:
    expected = destination_id(product, facts, answers=answers)
    lines = [
        "# Destination conflict",
        "",
        "Two tool results disagree. Stop and show both. Do not ask the merchant to pick.",
        "Do not ask the user to resolve a lock.",
        "Do not continue to catalog, sample, or plan until inventory is internally consistent.",
        "",
        f"- Product: `{product}`",
        f"- Lock destination id: `{expected}`",
        "",
        "## Disagreeing results",
        "",
    ]
    surfaces = destination_surfaces(product, facts, answers)
    for name, found in surfaces.items():
        lines.append(f"- `{name}`: `{found or '(missing)'}`")
    lines.extend(["", "## Both results", ""])
    for name, found in disagreements:
        lines.append(f"- `{name}` returned `{found}` while the lock is `{expected}`.")
    return "\n".join(lines)


def destination_lines(
    product: str,
    facts: dict[str, Any] | None = None,
    answers: dict[str, Any] | None = None,
) -> list[str]:
    dest_id = destination_id(product, facts, answers=answers)
    locked = locked_destination(product, facts, answers=answers)
    reason = uc_cannot_reason(facts, answers=answers)
    lines = [
        f"- Destination id: `{dest_id}`" if dest_id else "- Destination id: (none)",
        f"- Locked destination: {locked}",
    ]
    if dest_id:
        lines.append("- Destination is locked. Do not ask the merchant to pick.")
    else:
        lines.append("- Do not invent a destination.")
    if dest_id == UC_ID:
        lines.append("- Session path: `POST /uc/v1/sessions`.")
        lines.append("- Flex is not the destination while Unified Checkout can do the job shown in the code.")
        lines.append(
            "- Flex only after the labelled user answer `uc_cannot=yes`. A code comment does not change this destination."
        )
    elif dest_id == FLEX_ID:
        lines.append(f"- UC-cannot reason: {reason}")
        lines.append("- Session path: `POST /microform/v2/sessions`.")
    elif dest_id == TMS_ID:
        lines.append("- TMS manage paths: `/tms/v2/customers` and customer-scoped payment instruments.")
        lines.append("- No payment action. Do not add `POST /pts/v2/payments` unless a payment product is also shown.")
        lines.append("- Do not invent a VAS hosted Accept Customer page.")
    elif dest_id == REPORTING_ID:
        lines.append("- Map each shown reporting method to the related VAS reporting REST call.")
        lines.append("- Payments REST is not the destination for reporting-only code.")
    return lines

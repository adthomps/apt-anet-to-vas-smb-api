"""Primary product, companion, and mixed-tree detection.

Guidance only. This module does not send a payment or invent merchant values.
"""

from __future__ import annotations

import re
from typing import Any

from anet_vas_smb_mcp.domain.destination import (
    is_hosted_uc_product,
)
from anet_vas_smb_mcp.domain.facts import (
    ANET_CODE_SIGNAL,
    _code_detection_blob,
    _collect_facts,
    _detection_blob,
    _without_disabled_modules,
)
from anet_vas_smb_mcp.domain.platforms import detect_platforms
from anet_vas_smb_mcp.domain.soap_signals import (
    REPORTING_CALLS,
    SOAP_CHARGE,
    SOAP_ENDPOINT,
)
from anet_vas_smb_mcp.utils.catalog import load_guidance_catalog
from anet_vas_smb_mcp.utils.scan import (
    is_doc_path,
)
from anet_vas_smb_mcp.utils.untrusted import quote_untrusted
from anet_vas_smb_mcp.utils.workstreams import SIGNALS


def _companion_catalog() -> dict[str, Any]:
    return load_guidance_catalog().get("companion_detection") or {}


def _signal_present(blob: str, signal: str) -> bool:
    if not signal:
        return False
    return bool(re.search(rf"(?i)(?<![A-Za-z0-9_]){re.escape(signal)}(?![A-Za-z0-9_])", blob))


def _detect_companions(facts: dict[str, Any], hint: str) -> list[dict[str, Any]]:
    # Code only: docs and prose never decide a companion. Disabled platform modules are ignored.
    blob = _code_detection_blob(facts)
    catalog = _companion_catalog()
    found: list[dict[str, Any]] = []
    for row in catalog.get("companions") or []:
        hits = [signal for signal in row.get("signals") or [] if _signal_present(blob, str(signal))]
        if not hits:
            continue
        found.append(
            {
                "id": row.get("id"),
                "name": row.get("name"),
                "destination": row.get("destination"),
                "signals": hits,
            }
        )
    return found


def _companion_lines(companions: list[dict[str, Any]], product: str, hint: str) -> list[str]:
    lines: list[str] = []
    catalog = _companion_catalog()
    if catalog.get("rule"):
        lines.append(str(catalog["rule"]))
    if catalog.get("source_url"):
        stamp = catalog.get("confirmed") or ""
        stamp_text = f" Confirmed {stamp}." if stamp else ""
        lines.append(f"Signals come from {catalog['source_url']}.{stamp_text} Code excerpts decide. A folder name or a client hint is not enough.")
    if hint.strip():
        hinted = hint.strip().lower()
        aliases = {
            "cim": "cim",
            "arb": "arb",
            "reporting": "reporting",
            "wallets": "wallets",
            "paypal": "paypal",
            "payer authentication": "payer_authentication",
            "payer_authentication": "payer_authentication",
            "avs": "avs",
            "cvv": "cvv",
        }
        wanted = aliases.get(hinted)
        detected_ids = {str(item.get("id") or "").lower() for item in companions}
        if wanted and wanted not in detected_ids:
            lines.append("Hint was not enough. Companion detection needs the source signals.")
    if not companions:
        lines.append("- (none shown from code signals)")
        return lines
    for item in companions:
        signals = ", ".join(f"`{signal}`" for signal in item.get("signals") or [])
        lines.append(f"- `{item.get('id')}` ({item.get('name')}): signals {signals}")
        destination = str(item.get("destination") or "follows the current integration")
        if product == "unidentified":
            lines.append(
                "  Destination follows the current integration. The primary product is unidentified. "
                f"Do not invent a destination. Rule: {destination}."
            )
        else:
            lines.append(f"  Destination {destination}. Current integration: `{product}`.")
        companion_id = str(item.get("id") or "")
        if companion_id in {"AVS", "CVV"} and is_hosted_uc_product(product):
            lines.append(
                "  Stays on the locked Unified Checkout path. AVS and CVV are not a REST API destination."
            )
        if companion_id in {"AVS", "CVV"} and product in {"AIM", "ANET API"}:
            lines.append("  Stays on the REST API card-payment path of this direct integration.")
        if companion_id == "CIM":
            lines.append(
                "  Existing CIM profiles need the official PCI-compliant data transfer to continue. This guide does not invent those steps."
            )
        if companion_id == "ARB":
            lines.append(
                "  Existing ARB subscriptions need the official PCI-compliant data transfer to continue. This guide does not invent those steps. Do not teach ARB numeric limits."
            )
    return lines


def _companion_next_calls(companions: list[dict[str, Any]]) -> list[str]:
    calls: list[str] = []
    for item in companions:
        companion_id = str(item.get("id") or "")
        if companion_id:
            calls.append(f"- `map_anet_concept` with `{companion_id}`")
            calls.append(f"- `get_field_map` with `{companion_id}`")
        if companion_id == "CIM":
            calls.append("- `get_integration_flow` with `cim_to_tms` for the CIM/ARB flow warning path")
        if companion_id == "ARB":
            calls.append("- `get_integration_flow` with `arb_to_rbs` for the CIM/ARB flow warning path")
    return calls


CHARGE_TYPES = re.compile(
    r"(?<![A-Za-z])(?:auth_?capture|auth_?only|capture_?only|prior_?auth_?capture)_?transaction", re.I
)


CREATE_TRANSACTION = re.compile(r"create_?transaction_?(?:request|controller)|\bcreate_transaction\b", re.I)


ARB_ONLY = re.compile(
    r"ARB(?:Create|Update|Cancel|Get)Subscription|ARBSubscriptionType|"
    r"Automat(?:ic|ed) Recurring Billing",
    re.I,
)


AIM_LEGACY = re.compile(r"\bx_tran_key\b", re.I)


ANET_API_HOST = re.compile(
    r"(?:api|apitest)\.authorize\.net/xml/v1/request\.api", re.I
)


SDK_MARKERS = re.compile(
    r"net\\authorize\\api|ANetEnvironment::|require\(\s*['\"]authorizenet['\"]\s*\)|APIContracts|APIControllers"
    r"|SDKConstants\.endpoint|AuthorizeNet\.Api\.Contracts\.V1|AuthorizeNet\.Api|ApiOperationBase|net\.authorize\.api"
    r"|from\s+authorizenet\s+import|apicontractsv1|AuthorizeNet::API|authorizenet/authorizenet",
    re.I,
)


ANET_DOC_MENTION = re.compile(
    r"createTransactionRequest|ARBCreateSubscriptionRequest|createCustomerProfileRequest|Accept\.js|Accept Hosted"
    r"|Authorize\.Net|Virtual Terminal|Silent Post",
    re.I,
)


def has_anet_code_signal(facts: dict[str, Any]) -> bool:
    """Any Authorize.Net signal in code (comments and docs do not count)."""
    raw = facts.get("fact_blob") if "fact_blob" in facts else facts.get("blob")
    blob = _detection_blob(_without_disabled_modules(str(raw or "")))
    return bool(ANET_CODE_SIGNAL.search(blob) or re.search(SIGNALS["gateway_name_code"], blob, re.I))


def _module_product(facts: dict[str, Any]) -> tuple[str, str]:
    for item in detect_platforms(_code_detection_blob(facts), list(facts.get("paths") or [])):
        if item.get("anet_module_shown") and item.get("module_product"):
            return str(item["module_product"]), str(item.get("name") or "")
    return "", ""


def _detect_product(facts: dict[str, Any], hint: str) -> tuple[str, list[str], list[str]]:
    blob = _code_detection_blob(facts)
    fields = set(facts.get("fields_present") or [])
    evidence: list[str] = []
    missing: list[str] = []
    doc_paths = [str(p) for p in facts.get("doc_paths") or []]
    if doc_paths:
        doc_text = "\n".join(
            str(item.get("excerpt") or "") for item in facts.get("items") or [] if is_doc_path(str(item.get("path") or ""))
        )
        if ANET_DOC_MENTION.search(doc_text):
            evidence.append(
                "Mentioned in docs (not a code signal; does not decide the product): "
                + ", ".join(quote_untrusted(p) for p in doc_paths[:4])
            )
    sim_bits = {
        "fingerprint": bool(re.search(r"fingerprint|x_fp_hash", blob, re.I)),
        "sequence": "x_fp_sequence" in fields,
        "timestamp": "x_fp_timestamp" in fields,
        "login": "x_login" in fields,
        "form_post": bool(re.search(r"test\.authorize\.net/gateway/transact\.dll|secure\.authorize\.net/gateway/transact\.dll", blob)),
    }
    no_card_inputs = not facts.get("card_inputs")
    # SIM evidence is listed only when a SIM-shaped signal exists. "No card inputs" is not a signal.
    if any(sim_bits[name] for name in ("fingerprint", "sequence", "timestamp", "form_post")):
        for name, present in sim_bits.items():
            if present:
                evidence.append(f"SIM signal present: {name}")
            else:
                missing.append(f"SIM signal missing: {name}")
    sim = all(sim_bits.values()) and no_card_inputs
    dpm = bool(facts.get("card_inputs"))
    accept_js = bool(re.search(r"Accept\.js|AcceptUI|opaqueData|Accept\.dispatchData", blob))
    browser_dpm = bool(re.search(r"""name\s*=\s*['"]x_card_num['"]""", blob, re.I))
    if dpm:
        evidence.append("Card fields on the merchant page (card inputs shown)")
    accept_hosted = bool(
        re.search(
            r"accept\.authorize\.net/payment/payment|test\.authorize\.net/payment/payment|Accept Hosted"
            r"|get_?hosted_?payment_?page_?(?:request|controller)",
            blob,
            re.I,
        )
    )
    charge = bool(CHARGE_TYPES.search(blob))
    create_tx = bool(CREATE_TRANSACTION.search(blob))
    anet_api = create_tx or charge
    aim_legacy = bool(AIM_LEGACY.search(blob))
    soap = bool(SOAP_ENDPOINT.search(blob))
    sdk = bool(SDK_MARKERS.search(blob))
    reporting = bool(REPORTING_CALLS.search(blob))
    stored = bool(
        re.search(r"customer_?profile|ARB(?:Create|Update|Cancel|Get)Subscription|x_subscription_id", blob, re.I)
    )
    simple = bool(re.search(r"buy now|simple checkout|payment button|\bQR\b", blob, re.I))
    silent = _has_silent_post(blob.lower())
    relay = "x_relay_url" in fields
    if sdk:
        evidence.append("Official Authorize.Net SDK in use")
    if soap:
        evidence.append(
            "SOAP endpoint present: SOAP CIM maps to TMS REST, SOAP ARB maps to Subscriptions REST, "
            "and SOAP reporting follows the reporting REST map. SOAP is not the Payment API."
        )
    if dpm and accept_js and not sim and "x_fp_hash" not in fields:
        evidence.append("Accept.js signal present: card fields feed Accept.dispatchData, not a DPM post")
        return "Accept.js", evidence, []
    if accept_hosted:
        evidence.append("Accept Hosted signal present: hosted payment page token or form URL")
        return "Accept Hosted", evidence, []
    if accept_js:
        evidence.append("Accept.js signal present")
        return "Accept.js", evidence, []
    # A merchant page can collect a card and still post the charge from the server.
    # Browser name=x_card_num is the DPM post. Server x_tran_key is AIM.
    # createTransactionRequest is ANET API XML or JSON. SOAP is for ARB and CIM.
    if anet_api and not browser_dpm:
        evidence.append(
            "ANET API signal present: createTransactionRequest or a charge transaction type "
            "(any case, SDK or raw XML or JSON)"
        )
        return "ANET API", evidence, []
    if aim_legacy and not browser_dpm:
        evidence.append("AIM signal present: x_tran_key name-value post to transact.dll")
        return "AIM", evidence, []
    if sim and dpm:
        evidence.append("SIM and DPM signals are both present. Card-field evidence decides DPM.")
        return "DPM", evidence, missing
    if dpm and not sim:
        return "DPM", evidence, []
    if sim:
        return "SIM", evidence, []
    if simple:
        evidence.append("Simple Checkout signal present")
        return "Simple Checkout", evidence, []
    if silent:
        evidence.append("Silent Post signal present")
        return "Silent Post", evidence, []
    if relay:
        evidence.append("Relay Response signal present: x_relay_url")
        return "Relay Response", evidence, []
    if reporting and not stored:
        evidence.append(
            "Reporting-only code: settled batch, transaction list, transaction detail, or batch statistics "
            "calls with no charge. Maps to reporting REST, not Payments REST."
        )
        return REPORTING_PRODUCT, evidence, []
    module_product, platform_name = _module_product(facts)
    if module_product:
        evidence.append(f"{platform_name} Authorize.Net module shown; the module's method is {module_product}")
        return module_product, evidence, []
    accept_customer = bool(
        re.search(
            r"get_?hosted_?profile_?page_?(?:request|controller)"
            r"|accept\.authorize\.net/customer"
            r"|test\.authorize\.net/customer"
            r"|Accept Customer",
            blob,
            re.I,
        )
    )
    if accept_customer and not (anet_api or aim_legacy or soap or sim or dpm or accept_js or accept_hosted or simple or silent or relay):
        evidence.append(
            "Accept Customer hosted CIM form shown. CIM stays the companion. "
            "No payment product is named. Destination is TMS REST manage. No payment action."
        )
        return "Accept Customer", evidence, missing
    soap_charge = bool(SOAP_CHARGE.search(blob))
    arb_only = bool(ARB_ONLY.search(blob))
    if arb_only and not (
        anet_api
        or aim_legacy
        or soap_charge
        or sim
        or dpm
        or accept_js
        or accept_hosted
        or simple
        or silent
        or relay
        or accept_customer
    ):
        evidence.append(
            "ARB-only code shown. No charge product is named. "
            "Destination is Subscriptions REST after the PCI-compliant data transfer acknowledgment. "
            "This guide does not invent those steps. Do not teach ARB numeric limits."
        )
        return ARB_PRODUCT, evidence, missing
    if hint.strip():
        missing.append("Hint was not enough. Detection needs the source signals.")
    gateway_hits = [
        str(item.get("path") or "")
        for item in facts.get("items") or []
        if re.search(SIGNALS["gateway_name_code"], str(item.get("excerpt") or ""), re.I)
    ]
    if gateway_hits and not evidence:
        evidence.append(
            "App code reads an Authorize.Net gateway name at "
            + ", ".join(quote_untrusted(path) for path in gateway_hits[:4])
            + ". That is not the platform module. The payment method is unnamed."
        )
    return "unidentified", evidence, missing or ["Excerpts are too thin to identify the product."]


def _shown_primary_products(facts: dict[str, Any]) -> list[str]:
    """Independent payment products shown in the excerpts. Companions are not products."""
    blob = _code_detection_blob(facts)
    fields = set(facts.get("fields_present") or [])
    found: list[str] = []
    sim_bits = {
        "fingerprint": bool(re.search(r"fingerprint|x_fp_hash", blob, re.I)),
        "sequence": "x_fp_sequence" in fields,
        "timestamp": "x_fp_timestamp" in fields,
        "login": "x_login" in fields,
        "form_post": bool(re.search(r"test\.authorize\.net/gateway/transact\.dll|secure\.authorize\.net/gateway/transact\.dll", blob)),
    }
    sim = all(sim_bits.values()) and not facts.get("card_inputs")
    dpm = bool(facts.get("card_inputs"))
    accept_js = bool(re.search(r"Accept\.js|AcceptUI|opaqueData|Accept\.dispatchData", blob))
    browser_dpm = bool(re.search(r"""name\s*=\s*['"]x_card_num['"]""", blob, re.I))
    accept_hosted = bool(
        re.search(
            r"accept\.authorize\.net/payment/payment|test\.authorize\.net/payment/payment|Accept Hosted"
            r"|get_?hosted_?payment_?page_?(?:request|controller)",
            blob,
            re.I,
        )
    )
    charge = bool(CHARGE_TYPES.search(blob))
    create_tx = bool(CREATE_TRANSACTION.search(blob))
    anet_api = create_tx or charge
    aim_legacy = bool(AIM_LEGACY.search(blob))
    simple = bool(re.search(r"buy now|simple checkout|payment button|\bQR\b", blob, re.I))
    silent = _has_silent_post(blob.lower())
    relay = "x_relay_url" in fields
    reporting = bool(REPORTING_CALLS.search(blob))
    stored = bool(
        re.search(r"customer_?profile|ARB(?:Create|Update|Cancel|Get)Subscription|x_subscription_id", blob, re.I)
    )
    accept_customer = bool(
        re.search(
            r"get_?hosted_?profile_?page_?(?:request|controller)"
            r"|accept\.authorize\.net/customer"
            r"|test\.authorize\.net/customer"
            r"|Accept Customer",
            blob,
            re.I,
        )
    )
    if accept_hosted:
        found.append("Accept Hosted")
    if accept_js:
        found.append("Accept.js")
    elif dpm and browser_dpm:
        found.append("DPM")
    if sim:
        found.append("SIM")
    if anet_api and not browser_dpm:
        found.append("ANET API")
    elif aim_legacy and not browser_dpm:
        found.append("AIM")
    if simple:
        found.append("Simple Checkout")
    if silent:
        found.append("Silent Post")
    if relay:
        found.append("Relay Response")
    if reporting and not stored and not found:
        found.append(REPORTING_PRODUCT)
    if accept_customer:
        found.append("Accept Customer")
    arb_only = bool(ARB_ONLY.search(blob))
    soap_charge = bool(SOAP_CHARGE.search(blob))
    if arb_only and not found and not soap_charge:
        found.append(ARB_PRODUCT)
    # Keep order, drop duplicates.
    unique: list[str] = []
    for name in found:
        if name not in unique:
            unique.append(name)
    return unique


def mixed_tree_products(facts: dict[str, Any]) -> list[str]:
    """Mixed only when independent payment families share one tree.

    Relay Response, Silent Post, and a server charge beside
    Accept.js or Accept Hosted are companions of one integration, not a mixed tree.
    """
    products = _shown_primary_products(facts)
    hosted = [name for name in products if name in {"SIM", "DPM", "Accept Hosted", "Accept.js"}]
    families: list[str] = []
    if len(hosted) > 1:
        families.extend(hosted)
    elif hosted:
        families.append(hosted[0])
    if "Simple Checkout" in products:
        families.append("Simple Checkout")
    if "Accept Customer" in products:
        families.append("Accept Customer")
    if "ARB" in products:
        families.append("ARB")
    direct = [name for name in products if name in {"AIM", "ANET API"}]
    if direct and not hosted:
        families.extend(direct)
    unique: list[str] = []
    for name in families:
        if name not in unique:
            unique.append(name)
    return unique if len(unique) > 1 else []


def mixed_tree_reply(products: list[str], facts: dict[str, Any] | None = None) -> str:
    named = ", ".join(f"`{name}`" for name in products)
    lines = [
        "# Mixed tree",
        "",
        "The excerpts show more than one Authorize.Net payment product: "
        f"{named}. Do not pick one product. Scan one integration folder at a time.",
    ]
    suggestions = mixed_tree_folder_suggestions(facts or {}, products)
    if suggestions:
        lines.extend(["", "Suggested sources:", ""])
        lines.extend(suggestions)
    lines.append("")
    return "\n".join(lines)


def mixed_tree_folder_suggestions(facts: dict[str, Any], products: list[str]) -> list[str]:
    """Group mixed-tree files by top-level folder and name a source to scan."""
    items = [item for item in (facts.get("items") or []) if not item.get("refused")]
    if not items:
        return []
    groups: dict[str, list[dict[str, Any]]] = {}
    for item in items:
        path = str(item.get("path") or "").replace("\\", "/")
        if not path:
            continue
        folder = path.split("/", 1)[0] if "/" in path else "."
        groups.setdefault(folder, []).append(item)
    if len(groups) <= 1 and "." in groups:
        return []
    wanted = set(products)
    lines: list[str] = []
    for folder in sorted(groups):
        folder_facts = _collect_facts(groups[folder])
        shown = [name for name in _shown_primary_products(folder_facts) if name in wanted or name in products]
        if not shown:
            shown = _shown_primary_products(folder_facts)
        if not shown:
            continue
        named = ", ".join(f"`{name}`" for name in shown)
        source = folder if folder != "." else "the repository root files"
        lines.append(f"- `{source}` shows {named}. Pass that folder as `source`.")
    return lines


REPORTING_PRODUCT = "Reporting"
ARB_PRODUCT = "ARB"


def _has_form_post(lowered: str) -> bool:
    return "transact.dll" in lowered or "x_fp_hash" in lowered


def _has_silent_post(lowered: str) -> bool:
    return bool(re.search(r"x_silent_post|silent_post_url|x_silent_post_url", lowered))


def _has_vas_path(lowered: str) -> bool:
    return any(
        token in lowered
        for token in (
            "visaacceptance.com",
            "/uc/v1/sessions",
            "/pts/v2/payments",
            "/notification-subscriptions",
            "/ipl/v2/",
            "/invoicing/v2/",
            "/tms/v2/",
            "/rbs/v1/",
            "/tss/v2/",
            "/flex/v2/",
            "/microform/v2/",
        )
    )


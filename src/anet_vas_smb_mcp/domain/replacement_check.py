"""Replacement audit rules used by check_replacement.

Guidance only. This module does not send a payment or invent merchant values.
"""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlparse

from anet_vas_smb_mcp.domain.common import YES_ANSWERS, normalize_environment
from anet_vas_smb_mcp.domain.plan import SAMPLE_MERCHANT_VALUES
from anet_vas_smb_mcp.utils.constants import ApiHosts
from anet_vas_smb_mcp.utils.ready_answers import (
    normalize_answer_set,
    normalize_origin,
)
from anet_vas_smb_mcp.utils.scan import (
    strip_comments,
)
from anet_vas_smb_mcp.utils.workstreams import (
    workstream_ids,
)

_HTTP_SIGNATURE_ARTIFACT_RE = re.compile(
    r"(?i)(?:v-c-date|signature\s*:\s*keyid\s*=|keyid\s*=|"
    r"host\s+date\s+request-target\s+digest|"
    r"signature\s+keyid)"
)


_HTTP_SIGNATURE_PHRASE_RE = re.compile(r"(?i)\bhttp\s+signature\b")


_HTTP_SIGNATURE_NEGATION_RE = re.compile(
    r"(?i)\b(no|not|never|don't|do not|out of|instead of|without|refuse[ds]?)\b"
)


def _leftover_http_signature(items: list[dict[str, Any]]) -> bool:
    """True when replacement excerpts still build HTTP Signature request headers.

    Standalone HS256 JWT ``HmacSHA256`` and webhook ``v-c-signature`` HMAC checks
    are not leftover HTTP Signature. Comments that negate HTTP Signature are ignored.
    """
    for item in items:
        cleaned = strip_comments(str(item.get("excerpt") or ""), str(item.get("path") or ""))
        lowered = cleaned.lower()
        compact = lowered.replace("-", "").replace("_", "").replace(" ", "")
        has_hmac = "hmacsha256" in compact
        has_artifact = bool(_HTTP_SIGNATURE_ARTIFACT_RE.search(cleaned))
        if has_artifact:
            return True
        if has_hmac and re.search(r"(?i)\bsignature\b", cleaned) and re.search(r"(?i)\bkeyid\b", cleaned):
            return True
        for line in cleaned.splitlines():
            if _HTTP_SIGNATURE_PHRASE_RE.search(line) and not _HTTP_SIGNATURE_NEGATION_RE.search(line):
                return True
    return False


ANET_NEW_PAYMENT_TYPES = (
    "authcapturetransaction",
    "authonlytransaction",
    "captureonlytransaction",
    "priorauthcapturetransaction",
    "gethostedpaymentpagerequest",
    "transact.dll",
    "x_fp_hash",
    "accept.authorize.net/payment",
    "js.authorize.net/v1/accept",
    "jstest.authorize.net",
    "x_relay_url",
    "createcustomerprofilerequest",
    "createcustomerpaymentprofilerequest",
    "arbcreatesubscriptionrequest",
    "arbupdatesubscriptionrequest",
)


LEGACY_REFUND_KEYS = ("anet_legacy_refund_path", "legacy_refund_path", "anet_refund_path")

# AIM, SIM, and DPM send sale type as a name-value pair.
# XML/JSON API and Accept Hosted use transactionType values such as authCaptureTransaction.
_ANET_NVP_SALE_RE = re.compile(
    r"""(?ix)
    (?:
        \bx_type["']?\s*(?:[:=,]|\s)\s*["']?(?:auth_capture|auth_only|prior_auth_capture|capture_only)\b
      | \[\s*["']x_type["']\s*,\s*["'](?:auth_capture|auth_only|prior_auth_capture|capture_only)["']
      | name\s*=\s*["']x_type["'][^>]{0,80}value\s*=\s*["'](?:auth_capture|auth_only|prior_auth_capture|capture_only)["']
    )
    """
)


def _has_anet_nvp_sale(lowered: str) -> bool:
    """True when a replacement still posts an Authorize.Net x_type sale or capture value."""
    return bool(_ANET_NVP_SALE_RE.search(lowered))


def _is_legacy_refund_only(lowered: str) -> bool:
    """True when the remaining Authorize.Net calls only refund or void older payments."""
    if not re.search(r"refundtransaction|voidtransaction", lowered):
        return False
    if _has_anet_nvp_sale(lowered):
        return False
    return not any(token in lowered for token in ANET_NEW_PAYMENT_TYPES)


def _legacy_refund_answered(answers: dict[str, Any]) -> bool:
    for key in LEGACY_REFUND_KEYS:
        value = str(answers.get(key) or "").strip().lower()
        if value in YES_ANSWERS or value in {"refund_only", "refund only"}:
            return True
    return False


def _has_anet_payment_path(lowered: str) -> bool:
    compact = lowered.replace("_", "").replace("-", "").replace(" ", "")
    if any(
        token in compact
        for token in (
            "authcapturetransaction",
            "authonlytransaction",
            "captureonlytransaction",
            "priorauthcapturetransaction",
        )
    ):
        return True
    if _has_anet_nvp_sale(lowered):
        return True
    if "gethostedpaymentpagerequest" in compact:
        return True
    return any(
        token in lowered
        for token in (
            "createtransactionrequest",
            "transact.dll",
            "test.authorize.net/gateway",
            "secure.authorize.net/gateway",
            "accept.authorize.net/payment",
            "apitest.authorize.net/xml",
            "api.authorize.net/xml",
            "x_fp_hash",
            "jstest.authorize.net",
            "js.authorize.net/v1/accept",
            "x_relay_url",
            "createcustomerprofilerequest",
            "createcustomerpaymentprofilerequest",
            "arbcreatesubscriptionrequest",
            "arbupdatesubscriptionrequest",
            "arbcancelsubscriptionrequest",
        )
    )


def _inventory_sale_type(facts: dict[str, Any], answers: dict[str, Any]) -> bool:
    sale = str(facts.get("x_type") or answers.get("x_type") or answers.get("sale_type") or "").upper()
    if sale in {"AUTH_CAPTURE", "AUTHCAPTURE", "SALE"}:
        return True
    blob = str(facts.get("blob") or "").lower()
    return "auth_capture" in blob or "authcapturetransaction" in blob or "auth capture" in blob


def _replacement_keeps_sale(lowered: str) -> bool:
    return (
        "auth_capture" in lowered
        or "authcapture" in lowered
        or re.search(r"processinginformation\.capture\s*[:=\s]\s*true", lowered) is not None
        or '"capture": true' in lowered
        or "'capture': true" in lowered
        or "capture: true" in lowered
        or "type capture" in lowered
        or "completemandate" in lowered
    )


WORKSTREAM_REPLACEMENT_TOKENS = {
    "server_charge": ("/pts/v2/payments",),
    "cim_to_tms": ("/tms/v2/", "/tms/v1/"),
    "arb_to_subscriptions": ("/rbs/v1",),
    "webhooks": ("/notification-subscriptions", "v-c-signature"),
    "reporting": ("/tss/v2", "/reporting/"),
}


ANET_HANDLER_LEFT = re.compile(
    r"x_SHA2_Hash|x_MD5_Hash|X[-_]ANET[-_]SIGNATURE|silent[-_]post|net\.authorize\.(?:payment|customer|fraud)\.", re.I
)


def _workstream_replacement_flags(
    source_facts: dict[str, Any],
    product: str,
    companions: list[dict[str, Any]],
    answers: dict[str, Any],
    blob: str,
) -> list[str]:
    """Flag a detected workstream that has no replacement in the excerpts, a dropped ARB cancel
    route, and a Silent Post or Authorize.Net webhook handler left in place."""
    if not source_facts:
        return []
    lowered = blob.lower()
    ws_ids = workstream_ids(product or "unidentified", source_facts, companions, answers)
    if "plugin_swap" in ws_ids:
        return []
    flags: list[str] = []
    for ws_id, tokens in WORKSTREAM_REPLACEMENT_TOKENS.items():
        if ws_id not in ws_ids:
            continue
        if ws_id == "webhooks" and not re.search(
            r"x_SHA2_Hash|x_MD5_Hash|X[-_]ANET[-_]SIGNATURE|silent[-_ ]?post|net\.authorize\.", str(source_facts.get("code_blob") or ""), re.I
        ):
            continue  # relay-only pages move with the checkout
        if not any(token in lowered for token in tokens):
            flags.append(f"Detected workstream `{ws_id}` has no replacement in these excerpts.")
    source_code = str(source_facts.get("code_blob") or source_facts.get("blob") or "")
    if "arb_to_subscriptions" in ws_ids and re.search(r"ARBCancelSubscription", source_code, re.I):
        if "cancel" not in lowered:
            flags.append(
                "The ARB cancel route (ARBCancelSubscriptionRequest) has no Subscriptions replacement in these excerpts. "
                "Map the cancel route too, so a member who cancels is not billed."
            )
    if "webhooks" in ws_ids and ANET_HANDLER_LEFT.search(blob):
        flags.append(
            "A Silent Post or Authorize.Net webhook handler is still in the replacement. The webhooks workstream moves it "
            "to a VAS webhook subscription verified with v-c-signature."
        )
    return flags


def _supplied_values(answers: dict[str, Any], facts: dict[str, Any], source_blob: str) -> str:
    parts = [str(value) for value in answers.values() if str(value).strip()]
    # Normalized answers count too (en-US answered is en_US in code).
    parts.extend(str(value) for value in normalize_answer_set(answers)["stored"].values() if str(value).strip())
    if str(answers.get("add_payment_types") or "").strip().lower() in {"no", "n", "false"} or answers.get(
        "allowedPaymentTypes"
    ) or answers.get("allowed_payment_types"):
        # Card-only answered: the card entry type follows from the answer, not from a sample.
        parts.append("PANENTRY")
    for key in ("amount", "currency", "x_type", "x_method"):
        if facts.get(key):
            parts.append(str(facts.get(key)))
    if source_blob:
        parts.append(source_blob)
    return "\n".join(parts)


def _assumed_merchant_flags(
    blob: str,
    lowered: str,
    answers: dict[str, Any],
    facts: dict[str, Any],
    source_blob: str,
) -> list[str]:
    supplied = _supplied_values(answers, facts, source_blob)
    supplied_lower = supplied.lower()
    flags: list[str] = []
    for value, label in SAMPLE_MERCHANT_VALUES:
        if value.lower() in lowered and value.lower() not in supplied_lower:
            # Never reprint card numbers or other PAN-shaped sample digits in flags.
            if "card" in label.lower() or re.fullmatch(r"\d{13,19}", value):
                flags.append("Merchant value was not supplied: a card number.")
            else:
                flags.append(f"Merchant value was not supplied: {label}.")
    currency = ""
    currency_match = re.search(r"\b(USD|EUR|GBP|CAD|AUD)\b", blob)
    if currency_match:
        currency = currency_match.group(1)
    answered_currency = str(answers.get("currency") or facts.get("currency") or "")
    if currency and currency not in supplied and currency != answered_currency:
        flags.append("Merchant value was not supplied: a currency code.")
    test_card = re.search(r"\b(?:4\d{12}(?:\d{3})?|5[1-5]\d{14}|3[47]\d{13})\b", blob)
    if test_card and test_card.group(0) not in supplied:
        flags.append("Merchant value was not supplied: a card number.")
    # Deduplicate while keeping order.
    seen: set[str] = set()
    unique: list[str] = []
    for flag in flags:
        if flag not in seen:
            seen.add(flag)
            unique.append(flag)
    return unique


def _environment(value: Any) -> tuple[str, str]:
    if not str(value or "").strip():
        return "", ""
    env = normalize_environment(str(value))
    if env == "sandbox":
        return "Sandbox", ApiHosts.VAS_CAS
    if env == "production":
        return "Production", ApiHosts.VAS_PRODUCTION
    return "", ""


def _copied_anet_solution_flags(blob: str, source_facts: dict[str, Any], answers: dict[str, Any]) -> list[str]:
    """Flag a replacement that copies an Authorize.Net solution id into the VAS partner field."""
    source = str(source_facts.get("blob") or "")
    anet_ids = re.findall(
        r"""(?i)(?:solution\.id|setSolution\s*\(|<solution>\s*<id>|SOLUTION_ID|solution[_-]?id)\s*[\"']?\s*[:=]?\s*[\"']?([A-Za-z]{2,}\d[A-Za-z0-9._-]{1,}|\d{4,}[A-Za-z0-9._-]*)""",
        source,
    )
    anet_ids.extend(re.findall(r"\b(AAA\d{5,})\b", source))
    anet_ids = [item for item in anet_ids if item]
    lowered = blob.lower()
    answered = str(answers.get("vas_solution_id") or answers.get("solutionId") or "").strip()
    if answered and (answered in anet_ids or re.fullmatch(r"AAA\d{5,}", answered)):
        return [
            "The answered VAS `solutionId` matches an Authorize.Net solution id. "
            "Do not copy the Authorize.Net value."
        ]
    if not anet_ids:
        return []
    if "solutionid" not in lowered and "solution_id" not in lowered:
        return []
    for value in anet_ids:
        if value and value.lower() in lowered:
            return [
                "Replacement copies an Authorize.Net solution id into the VAS partner field. "
                "Use the VAS `solutionId` the partner supplies. Do not copy the Authorize.Net value."
            ]
    return []


def _origin_error(origin: str) -> str:
    status, _stored = normalize_origin(origin)
    if status in {"ok", "runtime"}:
        return ""
    parsed = urlparse(origin.strip())
    if parsed.scheme != "https" or not parsed.netloc:
        return "Stop. The origin must be https and must match the page. http, an IP origin, or a missing scheme is not valid."
    host = parsed.hostname or ""
    if re.fullmatch(r"\d{1,3}(?:\.\d{1,3}){3}", host):
        return "Stop. An IP origin is not a valid Unified Checkout target origin."
    return "Stop. A package-registry or other non-page host is not a Unified Checkout origin."


"""Move-plan destination helpers and carried fact lines.

Guidance only. This module does not send a payment or invent merchant values.
"""

from __future__ import annotations

import re
from typing import Any

from anet_vas_smb_mcp.domain.destination import (
    destination_id,
)
from anet_vas_smb_mcp.domain.destination import (
    locked_destination as locked_destination_text,
)
from anet_vas_smb_mcp.domain.facts import _amount_answer
from anet_vas_smb_mcp.utils.scan import (
    format_locations,
)


def _carried_lines(facts: dict[str, Any], answers: dict[str, Any]) -> list[str]:
    """What the code shows, then what the merchant answered. Comments and docs never count."""

    lines: list[str] = []
    if str(facts.get("code_product") or "") == "ARB":
        lines.append("- No charge product. ARB-only code locks to Subscriptions REST.")
        if facts.get("amount"):
            lines.append(f"- Amount: {facts.get('amount')}")
        elif answers.get("amount"):
            lines.append(f"- Amount: {answers.get('amount')} (answered)")
        else:
            lines.append("- Amount: not shown. Ask.")
        if facts.get("currency"):
            lines.append(f"- Currency: {facts.get('currency')}")
        elif answers.get("currency"):
            lines.append(f"- Currency: {answers.get('currency')} (answered)")
        else:
            lines.append("- Currency: not shown. Ask. Do not use a sample currency.")
        secret = facts.get("secret_stores") or []
        if secret:
            lines.append("- Secret store: " + ", ".join(str(item) for item in secret))
        elif answers.get("secret_store"):
            lines.append(f"- Secret store: {answers.get('secret_store')} (answered)")
        else:
            lines.append("- Secret store: not shown. Ask.")
        env = facts.get("environment")
        lines.append(f"- Environment in the code: {env or '(not shown)'}")
        return lines
    if str(facts.get("code_product") or "") == "Accept Customer":
        lines.append("- No payment amount, currency, or country. Accept Customer has no payment action.")
        secret = facts.get("secret_stores") or []
        if secret:
            lines.append("- Secret store: " + ", ".join(str(item) for item in secret))
        elif answers.get("secret_store"):
            lines.append(f"- Secret store: {answers.get('secret_store')} (answered)")
        else:
            lines.append("- Secret store: not shown. Ask.")
        env = facts.get("environment")
        lines.append(f"- Environment in the code: {env or '(not shown)'}")
        return lines
    amount_kind, amount_text = _amount_answer(answers)
    if facts.get("amount"):
        lines.append(f"- Amount: {facts.get('amount')}")
    elif facts.get("amount_mode") == "dynamic":
        where = format_locations(list(facts.get("amount_locations") or []), limit=3)
        lines.append(f"- Amount: dynamic, computed by the code{(' at ' + where) if where else ''}. Pass the same computed amount.")
    elif amount_kind == "dynamic":
        lines.append(f"- Amount: dynamic (answered: {amount_text}). Pass the computed cart or order total.")
    elif amount_kind == "fixed":
        lines.append(f"- Amount: {amount_text} (answered)")
    else:
        lines.append("- Amount: (not shown; ask)")
    currency = facts.get("currency")
    answered_currency = str(answers.get("currency") or "").strip().upper()
    if currency:
        lines.append(f"- Currency: {currency} ({facts.get('currency_source')})")
    elif answered_currency:
        lines.append(f"- Currency: {answered_currency} (answered)")
    else:
        lines.append("- Currency: not shown. Ask. Do not use a sample currency.")
    country = facts.get("country")
    answered_country = str(answers.get("country") or "").strip().upper()
    if country:
        lines.append(f"- Country: {country} ({facts.get('country_source')})")
    elif answered_country:
        lines.append(f"- Country: {answered_country} (answered)")
    else:
        lines.append("- Country: not shown. Ask. Do not assume a country.")
    receipt = facts.get("receipt_url") or ""
    cancel = facts.get("cancel_url") or ""
    if receipt:
        lines.append(f"- Return/receipt URL: {receipt} (code or config)")
    if cancel:
        lines.append(f"- Cancel URL: {cancel} (code or config)")
    lines.append(f"- Billing/AVS: {'carried from the code' if facts.get('billing_shown') else 'not shown'}")
    lines.append(
        f"- Email: {facts.get('email') or ('carried from the code' if facts.get('email_shown') else 'not shown')}"
    )
    lines.append(f"- CVV: {'carried from the code' if facts.get('cvv_shown') else 'not shown'}")
    stores = facts.get("secret_stores") or []
    if stores:
        lines.append("- Secret store: " + ", ".join(stores))
    elif str(answers.get("secret_store") or "").strip():
        lines.append(f"- Secret store: {str(answers.get('secret_store')).strip()} (answered)")
    if facts.get("environment_source"):
        lines.append(f"- Environment in the code: {facts.get('environment')} ({facts.get('environment_source')})")
    sale = str(facts.get("x_type") or "")
    answered_sale = str(answers.get("sale_type") or answers.get("capture") or answers.get("x_type") or "").strip()
    if sale:
        lines.append(f"- Sale type: {sale}")
    elif answered_sale:
        lines.append(f"- Sale type: {answered_sale} (answered)")
    else:
        lines.append("- Sale type: (not shown)")
    if sale.upper() == "AUTH_CAPTURE":
        lines.append(
            "- AUTH_CAPTURE stays a sale. A complete mandate uses sale type CAPTURE. "
            "Without a complete mandate, the server payment uses processingInformation.capture true. "
            "The server confirms the VAS payment id. A browser return is not that confirmation."
        )
    elif sale.upper() == "AUTH_ONLY":
        lines.append(
            "- AUTH_ONLY stays an authorization: processingInformation.capture false, then "
            "`POST /pts/v2/payments/{id}/captures` when the code captures today."
        )
    return lines


def _locked_destination(
    product: str,
    facts: dict[str, Any] | None = None,
    answers: dict[str, Any] | None = None,
) -> str:
    return locked_destination_text(product, facts, answers=answers)


def _confirmed_destination(value: Any, locked: str) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    return text


def _plan_destination(
    value: Any,
    locked: str,
    product: str,
    facts: dict[str, Any] | None = None,
    answers: dict[str, Any] | None = None,
) -> str:
    dest = destination_id(product, facts, answers=answers)
    if dest:
        return locked_destination_text(product, facts, answers=answers)
    # A caller-supplied destination is not evidence. Without a code signal or a
    # user claim that names the product, the destination stays unidentified.
    if not product or product in {"unidentified"}:
        return "Unidentified. Do not invent a destination."
    confirmed = _confirmed_destination(value, locked)
    if confirmed:
        return confirmed
    if product:
        return locked
    return "Unidentified. Do not invent a destination."


PRODUCT_NAMES = {
    "sim": "SIM",
    "dpm": "DPM",
    "aim": "AIM",
    "anet api": "ANET API",
    "anet api json": "ANET API",
    "anet api xml": "ANET API",
    "authorize.net json": "ANET API",
    "authorize.net xml": "ANET API",
    "accept hosted": "Accept Hosted",
    "accept_hosted": "Accept Hosted",
    "accept.js": "Accept.js",
    "acceptjs": "Accept.js",
    "accept_js": "Accept.js",
    "accept ui": "Accept.js",
    "accept customer": "Accept Customer",
    "arb": "ARB",
    "automatic recurring billing": "ARB",
    "simple checkout": "Simple Checkout",
    "silent post": "Silent Post",
    "relay response": "Relay Response",
}


SAMPLE_MERCHANT_VALUES = (
    ("10.00", "sample amount"),
    ("21.00", "sample amount"),
    ("12.00", "sample amount"),
    ("15.00", "sample amount"),
    ("25.00", "sample amount"),
    ("4111111111111111", "test card number"),
    ("https://merchant.example", "sample origin"),
    ("http://localhost:8080", "sample origin"),
    ("buyer@example.com", "sample bill-to"),
    ("1 Market St", "sample bill-to"),
    ("ANET_MIGRATION_DEMO", "sample order code"),
    ("ORDER-PLACEHOLDER", "sample order code"),
    ("PANENTRY", "sample payment type"),
    ("0.23", "sample clientVersion"),
    ("en_US", "sample locale"),
)


def _normalize_product(value: str) -> str:
    key = " ".join(value.strip().lower().replace("_", " ").replace("-", " ").split())
    if not key or key in {"unidentified", "unknown"}:
        return ""
    return PRODUCT_NAMES.get(key, value.strip())


def _destination_kind(destination: str, product: str) -> str:
    confirmed = destination.lower()
    flex_only = bool(re.search(r"\bflex\b", confirmed)) and "unified checkout" not in confirmed
    if flex_only:
        return "flex"
    if product == "Silent Post" or product == "Relay Response" or (
        "webhook" in confirmed and "unified checkout" not in confirmed
    ):
        # Relay Response and Silent Post move to Webhooks, not Unified Checkout session checks.
        if "unified checkout" not in confirmed:
            return "webhooks"
    if product == "Simple Checkout" or "pay by link" in confirmed:
        return "pay_by_link"
    if product in {"AIM", "ANET API"} or "direct custom api" in confirmed:
        return "payment"
    if product == "Accept Customer" or "tms rest" in confirmed or confirmed.startswith("tms"):
        return "tms"
    if product == "Reporting" or "reporting rest" in confirmed:
        return "reporting"
    if product == "ARB" or "subscriptions rest" in confirmed or "/rbs/v1" in confirmed:
        return "subscriptions"
    if product == "Accept.js":
        # Accept.js follows the current integration: direct nonce → matching REST, hosted → UC.
        if "unified checkout" in confirmed:
            return "uc"
        if "direct" in confirmed or "matching rest" in confirmed or "/pts/v2/payments" in confirmed:
            return "payment"
        return "unknown"
    if "unified checkout" in confirmed or product in {
        "SIM",
        "DPM",
        "Accept Hosted",
    }:
        return "uc"
    if "/pts/v2/payments" in confirmed or "echeck" in confirmed or "direct" in confirmed:
        return "payment"
    return "unknown"


def _map_concept(product: str) -> str:
    return {
        "SIM": "SIM",
        "DPM": "DPM",
        "AIM": "AIM",
        "ANET API": "ANET API",
        "Simple Checkout": "Simple Checkout",
        "Silent Post": "Silent Post",
        "Relay Response": "Relay Response",
        "Accept Hosted": "Accept Hosted",
        "Accept.js": "Accept.js",
        "Reporting": "Reporting",
        "Accept Customer": "Accept Customer",
        "ARB": "ARB",
    }.get(product, "")


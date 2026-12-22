"""Audience-shaped discovery reports for people who do not read code.

``merchant_owner`` gets a plain-language summary with a to-do list and a rough timeline.
``sales_engineer`` gets a scoping sheet: workstreams with effort ranges, phases, a risk
register, business questions, entitlement checks, and a decision summary.

Both read the same analysis as the developer report (``MoveToolHandler.analyze``) and the
same workstream detector as the plan, so the three never disagree. Nothing here sends a
payment, invents a merchant value, a price, or a date, or leaks rule text meant for the
assistant (see ``strip_assistant_rules``).
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any

from anet_vas_smb_mcp.utils.catalog import load_api_catalog, load_move_catalog
from anet_vas_smb_mcp.utils.workstreams import DATA_TRANSFER, TITLES, detect_workstreams

# --------------------------------------------------------------------------- audiences

AUDIENCE_IDS = ("merchant_developer", "isv_developer", "sales_engineer", "merchant_owner", "support")

_AUDIENCE_ALIASES = {
    "": "merchant_developer",
    "developer": "merchant_developer",
    "developers": "merchant_developer",
    "dev": "merchant_developer",
    "devs": "merchant_developer",
    "engineer": "merchant_developer",
    "programmer": "merchant_developer",
    "merchant developer": "merchant_developer",
    "merchant dev": "merchant_developer",
    "isv": "isv_developer",
    "isv developer": "isv_developer",
    "isv dev": "isv_developer",
    "platform": "isv_developer",
    "platform developer": "isv_developer",
    "partner": "isv_developer",
    "partner developer": "isv_developer",
    "saas": "isv_developer",
    "sales": "sales_engineer",
    "se": "sales_engineer",
    "sales engineer": "sales_engineer",
    "sales engineering": "sales_engineer",
    "solutions engineer": "sales_engineer",
    "solution engineer": "sales_engineer",
    "presales": "sales_engineer",
    "pre sales": "sales_engineer",
    "account executive": "sales_engineer",
    "owner": "merchant_owner",
    "merchant": "merchant_owner",
    "merchant owner": "merchant_owner",
    "business owner": "merchant_owner",
    "store owner": "merchant_owner",
    "shop owner": "merchant_owner",
    "business": "merchant_owner",
    "non technical": "merchant_owner",
    "support": "support",
    "support agent": "support",
    "support engineer": "support",
    "customer support": "support",
    "onboarding": "support",
    "help desk": "support",
    "helpdesk": "support",
}

_AUDIENCE_KEYWORDS = (
    ("isv", "isv_developer"),
    ("partner", "isv_developer"),
    ("sales", "sales_engineer"),
    ("solution", "sales_engineer"),
    ("owner", "merchant_owner"),
    ("support", "support"),
    ("onboard", "support"),
    ("develop", "merchant_developer"),
)


def normalize_audience(value: str) -> str:
    """Map free-text audience names to one of the five ids; "" when unknown."""
    text = re.sub(r"[\s_\-/]+", " ", str(value or "").strip().lower()).strip()
    text = re.sub(r"^(?:the|a|an|for)\s+", "", text)
    if text in AUDIENCE_IDS:
        return text
    if text.replace(" ", "_") in AUDIENCE_IDS:
        return text.replace(" ", "_")
    if text in _AUDIENCE_ALIASES:
        return _AUDIENCE_ALIASES[text]
    if text.endswith("s") and text[:-1] in _AUDIENCE_ALIASES:
        return _AUDIENCE_ALIASES[text[:-1]]
    for needle, audience in _AUDIENCE_KEYWORDS:
        if needle in text.split() or any(word.startswith(needle) for word in text.split()):
            return audience
    return ""


def unknown_audience_reply(value: str) -> str:
    from anet_vas_smb_mcp.utils.redact import mask_text
    from anet_vas_smb_mcp.utils.untrusted import quote_untrusted

    shown = quote_untrusted(mask_text(value))
    return (
        f"Unknown audience {shown}. Valid audiences: "
        + ", ".join(f"`{a}`" for a in AUDIENCE_IDS)
        + ". Everyday names work too: developer, ISV, sales engineer, owner, support."
    )


DEVELOPER_AUDIENCES = {"merchant_developer", "isv_developer"}
BUSINESS_AUDIENCES = {"merchant_owner", "sales_engineer"}

# --------------------------------------------------------------------------- assistant rules

# Patterns (regex, case-insensitive) for instructions to the assistant, not facts for a reader.
ASSISTANT_RULE_PATTERNS = (
    r"\bdo not\b",
    r"\bdon't\b",
    r"does not invent",
    r"this guide does not",
    r"ask and wait",
    r"\blocked\b",
    r"manual\s+move\s+warning",
    r"wait before",
    r"silence is not",
    r"not assumed",
    r"never invent",
)
_RULE_RE = re.compile("|".join(ASSISTANT_RULE_PATTERNS), re.I)
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z`(])")


def strip_assistant_rules(text: str) -> tuple[str, list[str]]:
    """Drop sentences that are rules for the assistant. Returns (clean text, removed sentences)."""
    out: list[str] = []
    removed: list[str] = []
    in_fence = False
    for line in text.splitlines():
        if line.strip().startswith("```"):
            in_fence = not in_fence
            out.append(line)
            continue
        if in_fence or not _RULE_RE.search(line):
            out.append(line)
            continue
        match = re.match(r"^(\s*(?:[-*]\s+(?:\[ \]\s+)?)?(?:`[^`]+`:\s+)?)(.*)$", line)
        prefix, body = (match.group(1), match.group(2)) if match else ("", line)
        kept: list[str] = []
        for sentence in _SENTENCE_SPLIT.split(body):
            if _RULE_RE.search(sentence):
                removed.append(sentence.strip())
            else:
                kept.append(sentence)
        rest = " ".join(s for s in kept if s.strip()).strip()
        if rest and not re.fullmatch(r"[\W_]*", rest):
            out.append(prefix + rest)
    cleaned = "\n".join(out)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned, removed


def assistant_notes_block(removed: list[str]) -> list[str]:
    notes: list[str] = []
    for note in list(load_move_catalog().get("assistant_notes") or []) + removed:
        note = str(note).strip()
        if note and not any(note in existing for existing in notes):
            notes.append(note)
    if not notes:
        return []
    return ["", "## Notes for the assistant", "", "Rules for the AI assistant. Not part of the report for the merchant.", ""] + [
        f"- {n}" for n in notes
    ]


# --------------------------------------------------------------------------- dates and notes


def mle_date_text() -> str:
    raw = str((load_api_catalog().get("deadlines") or {}).get("mle_mandatory") or "")
    try:
        parsed = date.fromisoformat(raw)
    except ValueError:
        return raw
    return f"{parsed.strftime('%B')} {parsed.day}, {parsed.year}"


def mle_note() -> str:
    template = str(load_move_catalog().get("mle_note") or "")
    return template.replace("{mle_date}", mle_date_text())


# --------------------------------------------------------------------------- portal uses


_VT_HINT = re.compile(r"virtual[\s_-]*terminal|\bvt\b|merchant interface|keyed|phone order|mail order|\bmoto\b", re.I)
_INVOICE_HINT = re.compile(r"invoic", re.I)
_INVOICE_CODE = re.compile(r"createInvoice|sendInvoice|/invoicing/", re.I)
_VT_DOC = re.compile(r"virtual[\s_-]*terminal", re.I)
_INVOICE_DOC = re.compile(r"\binvoicing\b|e-?mail invoice", re.I)
_ANET_DOC = re.compile(r"authorize\.net|authorizenet|merchant interface", re.I)


def detect_portal_uses(facts: dict[str, Any], product: str, hint: str = "") -> dict[str, str]:
    """Authorize.Net portal products the merchant already uses: ``{use: source}``.

    ``use`` is ``virtual_terminal`` or ``invoicing``; ``source`` is ``code``, ``hint``, or ``docs``.
    Docs prose can add a use but never changes the product the code shows.
    """
    uses: dict[str, str] = {}
    code = str(facts.get("code_blob") if "code_blob" in facts else facts.get("blob") or "")
    if product == "Invoicing" or _INVOICE_CODE.search(code):
        uses["invoicing"] = "code"
    if _VT_DOC.search(code):
        uses["virtual_terminal"] = "code"
    hint = hint or ""
    if _VT_HINT.search(hint):
        uses.setdefault("virtual_terminal", "hint")
    if _INVOICE_HINT.search(hint):
        uses.setdefault("invoicing", "hint")
    doc_paths = {str(p) for p in facts.get("doc_paths") or []}
    doc_text = "\n".join(
        str(item.get("excerpt") or "")
        for item in facts.get("items") or []
        if str(item.get("path") or "") in doc_paths
    )
    if doc_text and _ANET_DOC.search(doc_text):
        if _VT_DOC.search(doc_text):
            uses.setdefault("virtual_terminal", "docs")
        if _INVOICE_DOC.search(doc_text):
            uses.setdefault("invoicing", "docs")
    return uses


def report_workstreams(result: dict[str, Any], uses: dict[str, str]) -> list[dict[str, Any]]:
    """The plan's workstreams, plus portal products named in a hint or docs (marked as such)."""
    rows = detect_workstreams(result["product"], result["facts"], result["companions"])
    have = {row["id"] for row in rows}
    for use in ("virtual_terminal", "invoicing"):
        source = uses.get(use)
        if source and use not in have:
            note = "Named by the user." if source == "hint" else "Mentioned in the merchant's docs; confirm."
            rows.append({"id": use, "title": TITLES.get(use, use), "locations": [], "notes": [note]})
    order = {ws: i for i, ws in enumerate(TITLES)}
    rows.sort(key=lambda r: order.get(r["id"], 99))
    if any(r["id"] in {"virtual_terminal", "invoicing"} for r in rows) and not any(
        r["id"] == "anet_refund_only" for r in rows
    ):
        rows.append({"id": "anet_refund_only", "title": TITLES["anet_refund_only"], "locations": [], "notes": []})
    return rows


def code_files(workstreams: list[dict[str, Any]]) -> set[str]:
    files: set[str] = set()
    for row in workstreams:
        if row["id"] in {"anet_refund_only", "virtual_terminal"}:
            continue
        for loc in row.get("locations") or []:
            files.add(str(loc.get("path")))
    return files


def portal_only(result: dict[str, Any], uses: dict[str, str]) -> bool:
    """No Authorize.Net code product; only portal products (Virtual Terminal, Invoicing)."""
    return bool(uses) and result["product"] in {"unidentified", "Invoicing"} and not result["companions"] and not any(
        p.get("anet_module_shown") for p in result["platforms"]
    )


def size_text(result: dict[str, Any], uses: dict[str, str], workstreams: list[dict[str, Any]]) -> str:
    from anet_vas_smb_mcp.tools.move_tools import _size  # local import: cycle

    product, companions, platforms = result["product"], result["companions"], result["platforms"]
    if portal_only(result, uses):
        return "small (portal setup and staff training)"
    ids = {str(c.get("id") or "") for c in companions}
    checkout = any(r["id"] == "checkout" for r in workstreams)
    if (
        uses
        and product in {"AIM", "ANET API"}
        and not ids.intersection({"CIM", "ARB"})
        and not checkout
        and len(code_files(workstreams)) <= 1
        and not any(p.get("anet_module_shown") for p in platforms)
    ):
        return "small (portal setup and staff training, plus one script to update)"
    return _size(product, companions, platforms)


def size_bucket(size: str) -> str:
    text = size.lower()
    for bucket in ("large", "medium", "small"):
        if text.startswith(bucket):
            return bucket
    return "medium"


# --------------------------------------------------------------------------- plain language

PLAIN_TODAY = {
    "SIM": "a payment page hosted by Authorize.Net that your website sends customers to",
    "DPM": "a card form on your website that sends payments to Authorize.Net",
    "SIM and DPM": "Authorize.Net payment pages and a card form on your website",
    "Accept Hosted": "a payment page hosted by Authorize.Net",
    "Accept.js": "a card form on your website that sends payments to Authorize.Net",
    "AIM": "your own system charging cards through Authorize.Net behind the scenes",
    "ANET API": "your own system charging cards through Authorize.Net XML or JSON",
    "Simple Checkout": "Authorize.Net payment buttons or links",
    "Invoicing": "Authorize.Net email invoices",
    "Silent Post": "automatic payment notices from Authorize.Net to your system",
    "Relay Response": "a page customers return to after paying on Authorize.Net",
    "Reporting": "reports your system pulls from Authorize.Net",
}

PLAIN_COMPANION = {
    "CIM": "saved cards",
    "ARB": "automatic recurring billing",
    "wallets": "Apple Pay or Google Pay",
    "payer_authentication": "extra cardholder checks (3-D Secure)",
    "reporting": "reports pulled from Authorize.Net",
    "PayPal": "PayPal",
    "eCheck": "bank account (eCheck) payments",
}

PLAIN_USE = {"virtual_terminal": "the Authorize.Net Virtual Terminal for keyed payments", "invoicing": "Authorize.Net invoicing"}

OWNER_CHANGES = {
    "plugin_swap": "Your store swaps its Authorize.Net payment plugin for the Visa Acceptance Solutions SMB plugin.",
    "checkout": "Your website checkout changes to the new checkout from Visa Acceptance Solutions SMB.",
    "server_charge": "The part of your system that charges cards behind the scenes is updated to use Visa Acceptance Solutions SMB.",
    "cim_to_tms": "Saved cards move to secure card storage in Visa Acceptance Solutions SMB, through the official card-data transfer.",
    "arb_to_subscriptions": "Automatic recurring billing moves to subscription billing in Visa Acceptance Solutions SMB. Each subscriber switches only once the new schedule is live, so nobody is billed twice.",
    "webhooks": "Automatic payment notices to your systems are reconnected to Visa Acceptance Solutions SMB.",
    "reporting": "Reporting jobs that call Authorize.Net move to the related Visa Acceptance Solutions SMB reporting REST calls.",
    "invoicing": "Invoices move to Invoicing in the new portal. One-off payment requests can use Pay by Link.",
    "pay_by_link": "Payment buttons and links are recreated as Pay by Link links.",
    "wallets": "Apple Pay and Google Pay stay available in the new checkout once you turn them on in the new portal.",
    "payer_auth": "Extra cardholder checks (3-D Secure) carry over to the new checkout.",
    "virtual_terminal": "Staff key phone and mail orders into the Virtual Terminal in the new portal instead of the Authorize.Net one.",
    "partner_onboarding": "Each business your software serves gets its own Visa Acceptance Solutions SMB account and logins.",
    "anet_refund_only": "Refunds of payments taken before the switch are still done in Authorize.Net.",
}

OWNER_CUSTOMERS = {
    "plugin_swap": "Customers pay through the new payment plugin on the same store.",
    "checkout": "Customers see the new checkout when they pay on your website. You choose how it looks.",
    "cim_to_tms": "Customers with a saved card keep it once the official card-data transfer is done. Until then they keep paying as they do today.",
    "arb_to_subscriptions": "Subscribers keep being billed on their usual schedule and are not billed twice.",
    "invoicing": "Invoice emails and payment links come from Visa Acceptance Solutions SMB.",
    "pay_by_link": "Payment links and buttons open a Visa Acceptance Solutions SMB payment page.",
    "wallets": "Apple Pay and Google Pay stay on offer once turned on.",
    "payer_auth": "Some customers may be asked by their bank to confirm a payment, as today.",
    "virtual_terminal": "Nothing changes for customers who order by phone or mail.",
}

BUSINESS_QUESTIONS = {
    "environment": "Do you already have Visa Acceptance Solutions SMB Sandbox (test) access, and when would you like to go live?",
    "language": "Who maintains the payment code today, and what is it written in?",
    "jwt_form": "Who on your team will create the API keys in the new portal?",
    "product": "Which Authorize.Net products do you use today: website checkout, Virtual Terminal, invoices, saved cards, or subscriptions?",
    "country": "Which countries and currencies do you sell in?",
    "locale": "Which countries and currencies do you sell in?",
    "currency": "Which countries and currencies do you sell in?",
    "origin": "What is the website address where customers pay, and which pages do they return to afterwards?",
    "receipt_url": "What is the website address where customers pay, and which pages do they return to afterwards?",
    "cancel_url": "What is the website address where customers pay, and which pages do they return to afterwards?",
    "amount": "How is the amount set today: cart total, fixed price, or invoice amount?",
    "checkout_layout": "How should checkout look: embedded in your page, a Pay button, or card fields?",
    "add_payment_types": "Would you like to offer more ways to pay, such as Apple Pay or Google Pay?",
    "save_credentials": "Should customers be able to save a card for next time?",
    "payer_auth": "Do you want extra cardholder checks (3-D Secure) at checkout?",
    "fulfillment_needs_webhook": "Must orders be fulfilled the moment a payment is approved, even if the customer closes the page?",
    "send_receipt_email": "Do you want to send your own payment receipt emails?",
    "capture": "Do you charge right away, or authorize first and charge when you ship?",
    "bill_to": "Do you collect the billing address for fraud checks?",
    "follow_on": "Do staff refund, void, or capture payments from your own system today?",
    "partner_integration": "Is this software you provide to other businesses (a partner or platform integration)?",
    "secret_store": "Where does your team keep passwords and keys for live systems?",
    "cim_arb_manual_move_ack": "Saved cards or subscriptions were found: are you ready to request the official PCI-compliant data transfer?",
    "webhook_url": "Which of your systems need to hear about payments automatically?",
    "webhook_events": "Which of your systems need to hear about payments automatically?",
    "health_check_url": "Which of your systems need to hear about payments automatically?",
    "invoices": "Which open invoices and invoice templates need to be recreated?",
    "link_shape": "Do you use payment buttons, links, or QR codes, and is the amount fixed or set by the customer?",
    "amount_mode": "Do you use payment buttons, links, or QR codes, and is the amount fixed or set by the customer?",
}

# Workstream -> VAS SMB package capabilities it needs.
WORKSTREAM_CAPABILITIES = {
    "checkout": ["unified_checkout"],
    "server_charge": ["rest_api"],
    "cim_to_tms": ["tms"],
    "arb_to_subscriptions": ["subscriptions"],
    "webhooks": ["webhooks"],
    "reporting": ["rest_api"],
    "invoicing": ["invoicing", "pay_by_link"],
    "pay_by_link": ["pay_by_link"],
    "wallets": ["unified_checkout"],
    "payer_auth": ["payer_authentication"],
    "virtual_terminal": ["virtual_terminal"],
}

WORKSTREAM_SHORT = {
    "plugin_swap": "plugin swap",
    "checkout": "checkout",
    "server_charge": "server charge",
    "cim_to_tms": "saved cards",
    "arb_to_subscriptions": "recurring billing",
    "webhooks": "notifications",
    "reporting": "reporting",
    "invoicing": "invoicing",
    "pay_by_link": "payment links",
    "wallets": "wallets",
    "payer_auth": "3-D Secure",
    "virtual_terminal": "Virtual Terminal",
    "partner_onboarding": "multi-merchant onboarding",
    "anet_refund_only": "Authorize.Net refunds",
}


def _join(items: list[str]) -> str:
    items = [i for i in items if i]
    if not items:
        return ""
    if len(items) == 1:
        return items[0]
    return ", ".join(items[:-1]) + " and " + items[-1]


def _today_items(result: dict[str, Any], uses: dict[str, str]) -> list[str]:
    items: list[str] = []
    plugin = next((p for p in result["platforms"] if p.get("anet_module_shown")), None)
    if plugin:
        items.append(f"the Authorize.Net plugin on your {plugin['name']} store")
    elif result["product"] in PLAIN_TODAY and not (result["product"] == "Invoicing" and "invoicing" in uses):
        items.append(PLAIN_TODAY[result["product"]])
    for use in ("virtual_terminal", "invoicing"):
        if use in uses:
            items.append(PLAIN_USE[use])
    for comp in result["companions"]:
        text = PLAIN_COMPANION.get(str(comp.get("id") or ""))
        if text and text not in items:
            items.append(text)
    return items


def _stored_data(result: dict[str, Any]) -> list[str]:
    ids = {str(c.get("id") or "") for c in result["companions"]}
    return [x for x in ("CIM", "ARB") if x in ids]


def _plain_extras(result: dict[str, Any], uses: dict[str, str]) -> list[tuple[str, str]]:
    from anet_vas_smb_mcp.tools.move_tools import suggest_enhancement_rows  # local import: cycle

    # Discovery is the first scan. Extras wait until the core move is mapped.
    return []


def _entitlement_rows(result: dict[str, Any], workstreams: list[dict[str, Any]]) -> list[tuple[str, str, str]]:
    """(item, capability names, status) for every capability the move needs."""
    package = load_move_catalog().get("vas_smb_package") or {}
    names = {row["id"]: row["name"] for row in package.get("capabilities") or []}
    rows: list[tuple[str, str, str]] = []
    seen: set[str] = set()
    for ws in workstreams:
        caps = WORKSTREAM_CAPABILITIES.get(ws["id"])
        if caps is None:
            continue
        label = TITLES.get(ws["id"], ws["id"])
        if label in seen:
            continue
        seen.add(label)
        rows.append((label, ", ".join(names.get(c, c) for c in caps), "in package"))
    for fit in result["fit"]:
        item = str(fit["item"])
        if fit["status"] == "in_package" or item in seen:
            continue
        seen.add(item)
        rows.append((item, "no match in the VAS SMB package", "confirm entitlement"))
    for ws in workstreams:
        if ws["id"] == "partner_onboarding" and "partner" not in seen:
            seen.add("partner")
            rows.append(("Partner and multi-merchant onboarding", "partner programme terms", "confirm entitlement"))
    return rows


def _timeline(bucket: str, mode: str, stored: bool) -> list[str]:
    timeline = load_move_catalog().get("timeline") or {}
    lines: list[str] = []
    for index, phase in enumerate(timeline.get("phases") or [], start=1):
        if phase.get("when") == "stored_data" and not stored:
            continue
        span = phase.get("all") or phase.get(mode) or phase.get(bucket) or phase.get("medium") or ""
        lines.append(f"{len(lines) + 1}. {phase['title']}: {span}.")
    if timeline.get("note"):
        lines.append("")
        lines.append(str(timeline["note"]))
    return lines


def _timeline_mode(result: dict[str, Any], uses: dict[str, str]) -> str:
    if any(p.get("anet_module_shown") for p in result["platforms"]):
        return "plugin"
    if portal_only(result, uses):
        return "portal_only"
    return ""


def _cost_of_waiting(result: dict[str, Any], uses: dict[str, str], extras: list[tuple[str, str]]) -> list[str]:
    lines = [
        "- Each month on Authorize.Net adds payments that can only be refunded on Authorize.Net, so the "
        "Authorize.Net account stays open longer after the switch.",
    ]
    if _stored_data(result):
        lines.append(
            "- Saved cards and subscriptions added before the official card-data transfer stay on Authorize.Net "
            "until that transfer is done."
        )
    if not portal_only(result, uses) and result["product"] not in {"unidentified"}:
        lines.append(
            f"- A required security update for the new connection (message-level encryption) takes effect on "
            f"{mle_date_text()}. Building it into the move avoids a second round of changes."
        )
    if extras:
        lines.append("- The optional extras below become available only after the move.")
    lines.append("- This report has no pricing. Ask your Visa Acceptance contact about costs.")
    return lines


def _ending_business() -> list[str]:
    return [
        "",
        "You can share this report as-is: it is plain Markdown, so you can paste it into a document or an email. "
        "It is guidance only and does not send any payment.",
    ]


# --------------------------------------------------------------------------- merchant owner


def owner_report(result: dict[str, Any], hint: str = "") -> str:
    uses = detect_portal_uses(result["facts"], result["product"], hint)
    workstreams = report_workstreams(result, uses)
    ws_ids = [w["id"] for w in workstreams]
    size = size_text(result, uses, workstreams)
    stored = bool(_stored_data(result))
    plugin = next((p for p in result["platforms"] if p.get("anet_module_shown")), None)
    extras = _plain_extras(result, uses)
    today = _today_items(result, uses)

    lines = ["# Your move to Visa Acceptance Solutions SMB", ""]
    lines.append(
        "A plain-language summary of moving your payments from Authorize.Net to Visa Acceptance Solutions SMB "
        "(VAS SMB)."
    )
    lines.append("")
    if today:
        lines.append(f"- What you use today: {_join(today)}.")
    else:
        lines.append("- What you use today: not clear yet from what we could see. Your developer can confirm.")
    lines.append(f"- Rough size: {size}. A planning estimate, not a quote.")
    multi_tenant = bool(result["facts"].get("multi_tenant"))
    if multi_tenant:
        # SaaS operator: the platform's merchants take the payments, each on its own account.
        lines.append(
            "- Your platform's merchants take the payments, each with its own Authorize.Net account."
        )

    lines.extend(["", "## What changes for you", ""])
    if multi_tenant:
        lines.append(
            "- Each of your platform's merchants gets its own Visa Acceptance Solutions SMB account and moves on "
            "its own schedule, starting with one pilot merchant."
        )
    for ws in ws_ids:
        text = OWNER_CHANGES.get(ws)
        if ws == "plugin_swap" and plugin:
            text = (
                f"Your {plugin['name']} store swaps its Authorize.Net payment plugin for the "
                f"{plugin['replacement']} plugin."
                if plugin.get("status") != "coming_soon"
                else f"The Visa-built connector for {plugin['name']} is coming soon; it is not available yet."
            )
        if text:
            lines.append(f"- {text}")
    if not ws_ids:
        lines.append("- No Authorize.Net payments were found in what we could see. Ask your developer to confirm.")
    lines.append("- You log in to the Visa Acceptance Solutions SMB portal for new payments, refunds of new payments, and reports.")
    lines.append("- You get new logins and keys for Visa Acceptance Solutions SMB; Authorize.Net logins and keys stay with Authorize.Net.")

    lines.extend(["", "## What your customers will see", ""])
    customer = [OWNER_CUSTOMERS[ws] for ws in ws_ids if ws in OWNER_CUSTOMERS]
    if "checkout" in ws_ids:
        customer.append("The Authorize.Net automatic receipt email does not carry over. You can choose to send your own.")
    if not customer:
        customer.append("Little or nothing: most of the change happens in your back office.")
    lines.extend(f"- {c}" for c in customer)

    lines.extend(["", "## What stays the same", ""])
    lines.append("- Your products, prices, and customers.")
    if plugin:
        lines.append(f"- Your {plugin['name']} store itself. Only the payment plugin changes.")
    elif "checkout" in ws_ids:
        lines.append("- Your website address and the rest of your website.")
    lines.append("- Payments already taken stay on Authorize.Net and are refunded there.")
    lines.append("- Your Authorize.Net payment history stays available while the Authorize.Net account is open.")

    lines.extend(["", "## Your to-do list", ""])
    if stored:
        what = _join([{"CIM": "saved cards", "ARB": "recurring billing subscriptions"}[x] for x in _stored_data(result)])
        lines.append(f"- [ ] Request the official card-data transfer for your {what}. Code cannot move this data.")
    if multi_tenant:
        lines.append(
            "- [ ] Have each of your platform's merchants keep its Authorize.Net account open for refunds until "
            "that merchant's last refund window closes."
        )
    else:
        lines.append(
            "- [ ] Keep your Authorize.Net account open for refunds until the refund window for your last "
            "Authorize.Net payment closes."
        )
    lines.append("- [ ] Get Visa Acceptance Solutions SMB Sandbox (test) and Production (live) access.")
    if plugin and plugin.get("status") != "coming_soon":
        lines.append(f"- [ ] Ask whoever runs your store to install the {plugin['replacement']} plugin.")
    trained = "the new portal and Virtual Terminal" if "virtual_terminal" in ws_ids else "the new portal"
    lines.append(f"- [ ] Train staff on {trained}.")
    for item, _caps, status in _entitlement_rows(result, workstreams):
        if status == "confirm entitlement":
            label = PLAIN_COMPANION.get(item, item)
            lines.append(f"- [ ] Confirm with your Visa Acceptance contact that your account includes {label}.")
    if extras:
        lines.append("- [ ] Tell your developer which optional extras you want, if any.")

    lines.extend(["", "## Cutover timeline", ""])
    lines.extend(_timeline(size_bucket(size), _timeline_mode(result, uses), stored))

    lines.extend(["", "## Cost of waiting", ""])
    lines.extend(_cost_of_waiting(result, uses, extras))

    lines.extend(["", "## Optional extras", ""])
    if extras:
        lines.append("None of these are needed for the move. Pick any you want now, later, or not at all.")
        lines.append("")
        lines.extend(f"- {title}: {gain}" for title, gain in extras)
    else:
        lines.append("- None suggested.")
    lines.extend(_ending_business())
    text, _removed = strip_assistant_rules("\n".join(lines))
    return text


# --------------------------------------------------------------------------- sales engineer


def _summary_line(result: dict[str, Any], uses: dict[str, str], workstreams: list[dict[str, Any]], size: str) -> str:
    product = result["product"]
    names = []
    if product not in {"unidentified"}:
        names.append(product)
    names.extend(
        "Virtual Terminal" if u == "virtual_terminal" else "Invoicing" for u in uses if not (u == "invoicing" and product == "Invoicing")
    )
    names.extend(str(c.get("id")) for c in result["companions"] if c.get("id") in {"CIM", "ARB"})
    product_text = " + ".join(names) or "Authorize.Net product not identified yet"
    platform = ", ".join(p["name"] for p in result["platforms"]) or "custom code"
    ws_text = ", ".join(WORKSTREAM_SHORT.get(w["id"], w["id"]) for w in workstreams) or "none found"
    return f"{product_text} on {platform}; {len(workstreams)} workstream(s): {ws_text}; size {size}."


def _risk_rows(result: dict[str, Any], workstreams: list[dict[str, Any]]) -> list[tuple[str, str, str]]:
    ws_ids = {w["id"] for w in workstreams}
    rows: list[tuple[str, str, str]] = []
    stored = _stored_data(result)
    if stored:
        rows.append(
            (
                f"Stored-data transfer ({' and '.join(stored)})",
                "Saved cards or subscriptions cannot be moved by code.",
                f"Request the {DATA_TRANSFER} early. Keep those customers on Authorize.Net until it is done.",
            )
        )
    if "anet_refund_only" in ws_ids:
        rows.append(
            (
                "Refunds of Authorize.Net payments",
                "Payments taken before cutover are refunded, voided, or captured on Authorize.Net.",
                "Keep the Authorize.Net account and a refund-only path until the last refund window closes.",
            )
        )
    for plat in result["platforms"]:
        if plat.get("anet_module_shown"):
            status = "coming soon (not available yet)" if plat.get("status") == "coming_soon" else "available"
            rows.append(
                (
                    f"Platform plugin dependency ({plat['name']})",
                    f"The move depends on the replacement: {plat['replacement']}, {status}.",
                    "Confirm the platform version and test the replacement plugin on a staging store.",
                )
            )
    if "partner_onboarding" in ws_ids:
        rows.append(
            (
                "Multi-tenant / multi-merchant",
                "Each merchant needs its own VAS SMB credentials and its own cutover.",
                "Agree the per-merchant onboarding and schedule; confirm partner entitlement.",
            )
        )
    if "webhooks" in ws_ids:
        rows.append(
            (
                "Webhooks and order fulfillment",
                "Order fulfillment or back-office jobs rely on Authorize.Net notifications today.",
                "List every system that listens for payment events and test VAS webhooks in Sandbox.",
            )
        )
    if result["facts"].get("raw_card_on_server"):
        rows.append(
            (
                "PCI scope",
                "Card numbers reach the merchant's server today.",
                "Move card capture to the hosted checkout so card data stops reaching the server.",
            )
        )
    if not rows:
        rows.append(("None found", "No specific risk in the scanned code.", "Confirm with the merchant."))
    return rows


def sales_report(result: dict[str, Any], hint: str = "") -> str:
    catalog = load_move_catalog()
    effort = catalog.get("effort") or {}
    sizes = effort.get("sizes") or {}
    ws_size = effort.get("workstreams") or {}
    uses = detect_portal_uses(result["facts"], result["product"], hint)
    workstreams = report_workstreams(result, uses)
    size = size_text(result, uses, workstreams)
    stored = bool(_stored_data(result))
    extras = _plain_extras(result, uses)

    lines = ["# Move scoping sheet: Authorize.Net to Visa Acceptance Solutions SMB", ""]
    lines.append(f"**Summary:** {_summary_line(result, uses, workstreams, size)}")
    lines.append("")
    lines.append("A planning estimate, not a quote. No code in this sheet.")

    lines.extend(["", "## Effort by workstream", ""])
    lines.append("| Workstream | Size | Rough effort | Notes |")
    lines.append("|---|---|---|---|")
    for ws in workstreams:
        letter = str(ws_size.get(ws["id"], "M"))
        span = sizes.get(letter, "")
        parts = [str(n).rstrip(". ") for n in ws.get("notes") or []]
        if ws["id"] in set(effort.get("no_code_workstreams") or []):
            parts.append("configuration and training, no custom code")
        notes = "; ".join(p for p in parts if p)
        lines.append(f"| {TITLES.get(ws['id'], ws['id'])} | {letter} | {span} | {notes} |")
    if not workstreams:
        lines.append("| None found | - | - | Confirm the Authorize.Net products with the merchant. |")
    if stored:
        lines.append(f"| {DATA_TRANSFER[0].upper() + DATA_TRANSFER[1:]} | - | scheduled separately | Not developer time; request it early. |")
    lines.append("")
    lines.append(str(effort.get("note") or ""))

    lines.extend(["", "## Phases", ""])
    lines.extend(_timeline(size_bucket(size), _timeline_mode(result, uses), stored))

    lines.extend(["", "## Risk register", ""])
    lines.append("| Risk | Why it matters | Mitigation |")
    lines.append("|---|---|---|")
    for risk, why, mitigation in _risk_rows(result, workstreams):
        lines.append(f"| {risk} | {why} | {mitigation} |")

    lines.extend(["", "## Questions to ask the merchant", ""])
    from anet_vas_smb_mcp.tools.inventory_tools import question_groups  # local import: cycle

    start, go_live = question_groups(result["questions"])
    seen_questions: set[str] = set()
    for title, group in (("Needed to start", start), ("Before go-live", go_live)):
        asked: list[str] = []
        for q in group:
            text = BUSINESS_QUESTIONS.get(str(q.get("id")))
            if text and text not in seen_questions:
                seen_questions.add(text)
                asked.append(text)
        if asked:
            lines.append(f"{title}:")
            lines.extend(f"- {a}" for a in asked)
            lines.append("")
    portal_q = []
    if "virtual_terminal" in uses:
        portal_q.append("How many staff use the Virtual Terminal, and who needs a login on the new portal?")
    if "invoicing" in uses and uses["invoicing"] != "code":
        portal_q.append("How are invoices sent today: from the Authorize.Net portal, or from your own script?")
    if portal_q:
        lines.append("About the portal:")
        lines.extend(f"- {q}" for q in portal_q)
        lines.append("")
    if lines[-1] == "":
        lines.pop()
    if lines[-1] == "## Questions to ask the merchant" or lines[-1] == "":
        lines.append("- None from this scan.")

    lines.extend(["", "## Entitlement checks", ""])
    lines.append("| Used today / needed | VAS SMB capability | Status |")
    lines.append("|---|---|---|")
    for item, caps, status in _entitlement_rows(result, workstreams):
        lines.append(f"| {item} | {caps} | {status} |")

    lines.extend(["", "## Optional extras to discuss", ""])
    if extras:
        lines.extend(f"- {title}: {gain}" for title, gain in extras)
        lines.append("- Extras are separate from the core move and are added only when the merchant opts in.")
    else:
        lines.append("- None suggested.")

    lines.extend(["", "## Decision summary", ""])
    core = ", ".join(WORKSTREAM_SHORT.get(w["id"], w["id"]) for w in workstreams) or "nothing found yet"
    lines.append(f"- Core move: {core}. Size {size}.")
    confirm = [item for item, _c, status in _entitlement_rows(result, workstreams) if status == "confirm entitlement"]
    if confirm:
        lines.append(f"- Confirm entitlement before committing: {', '.join(confirm)}.")
    if stored:
        lines.append(f"- Start the {DATA_TRANSFER} request now; it sets the earliest date saved customers can move.")
    lines.append("- Keep the Authorize.Net account open, refund-only, until the last refund window closes.")
    if extras:
        lines.append(f"- {len(extras)} optional extra(s) to offer after the core move.")
    lines.extend(_ending_business())
    text, _removed = strip_assistant_rules("\n".join(lines))
    return text


# --------------------------------------------------------------------------- checklist


def business_checklist() -> str:
    lines = [
        "# Move checklist (for the merchant and the sales team)",
        "",
        "Plain-language steps for moving payments from Authorize.Net to Visa Acceptance Solutions SMB.",
        "",
        "- [ ] Get Visa Acceptance Solutions SMB Sandbox (test) access, then Production (live) access.",
        "- [ ] List what you use on Authorize.Net today: website checkout, Virtual Terminal, invoices, payment links, saved cards, subscriptions, and reports.",
        "- [ ] If you have saved cards or subscriptions on Authorize.Net, request the official card-data transfer "
        f"(the {DATA_TRANSFER}) early. Code cannot move that data.",
        "- [ ] Your developer builds and tests the new connection in Sandbox.",
        "- [ ] Train staff on the new portal (and the Virtual Terminal, if you key phone or mail orders).",
        "- [ ] Pick a go-live day. New payments go to Visa Acceptance Solutions SMB from that day.",
        "- [ ] Keep your Authorize.Net account open for refunds until the refund window for your last Authorize.Net payment closes.",
        "- [ ] Subscriptions switch only once the new schedule is live, so nobody is billed twice.",
        "- [ ] After the last refund window closes, retire Authorize.Net.",
        "- [ ] Tell your developer which optional extras you want, if any. They are separate from the core move.",
        "",
        "You can share this checklist as-is. It is guidance only and does not send any payment.",
    ]
    return "\n".join(lines)

"""Questionnaire used only when tools cannot identify the integration or solution.

Answers are user claims, not code signals. A claim does not override a product
the code already named. Locked destinations stay locked. The merchant is not
asked to pick a locked destination. A hosted shape or an Accept Customer claim
does not invent the product name SIM. An Accept Customer claim does not lock
Unified Checkout.
"""

from __future__ import annotations

import re
from typing import Any

QUESTIONNAIRE_IDS = (
    "q_intent",
    "q_card_entry",
    "q_product_names",
    "q_plugin_or_custom",
    "q_platform",
    "q_saved_cards",
)

QUESTIONNAIRE_QUESTIONS: tuple[tuple[str, str], ...] = (
    (
        "q_intent",
        "What are you trying to do with this Authorize.Net integration? "
        "Take a payment on your site, send a payment link, keep saved cards, "
        "run subscriptions, look up past payments, or something else? "
        "This answer is a user claim, not a code signal.",
    ),
    (
        "q_card_entry",
        "Where does the card get entered today? On an Authorize.Net page, in card fields "
        "on your page, on your server, in a payment button or link, or you are not sure? "
        "This answer is a user claim, not a code signal.",
    ),
    (
        "q_product_names",
        "If you are not sure of the product name, which of these does your site or code use: "
        "SIM, DPM, Accept Hosted, Accept.js, Accept UI, Accept Customer, AIM, ANET API XML or JSON, "
        "SOAP for ARB, CIM, or reporting, Simple Checkout, Relay Response, Silent Post, or webhooks? "
        "More than one can be true. “Not sure” stays open. This answer is a user claim, not a code signal.",
    ),
    (
        "q_plugin_or_custom",
        "Do payments run through a cart or platform plugin, through custom code, or through both? "
        "This answer is a user claim, not a code signal.",
    ),
    (
        "q_platform",
        "If a platform is in use, which one: Adobe Commerce, OpenCart, PrestaShop, Shopify, "
        "WooCommerce, NetSuite, QuickBooks, Sage, or another platform? "
        "This answer is a user claim, not a code signal.",
    ),
    (
        "q_saved_cards",
        "Do you have saved cards or subscriptions that must continue? Answer yes or no. "
        "If yes, the flow asks for the CIM or ARB acknowledgment and does not invent the transfer steps. "
        "This answer is a user claim, not a code signal.",
    ),
)

# Longest aliases first so "simple checkout" is not read as SIM.
CLAIM_PRODUCT_ALIASES = {
    "simple checkout": "Simple Checkout",
    "relay response": "Relay Response",
    "silent post": "Silent Post",
    "accept hosted": "Accept Hosted",
    "accept customer": "Accept Customer",
    "automatic recurring billing": "ARB",
    "automated recurring billing": "ARB",
    "soap arb": "ARB",
    "soap for arb": "ARB",
    "authorize.net xml": "ANET API",
    "authorize.net json": "ANET API",
    "anet api": "ANET API",
    "anet api xml": "ANET API",
    "anet api json": "ANET API",
    "accept.js": "Accept.js",
    "accept js": "Accept.js",
    "accept ui": "Accept.js",
    "sim": "SIM",
    "dpm": "DPM",
    "aim": "AIM",
    "arb": "ARB",
}

NAMED_PRODUCTS = {
    "SIM",
    "DPM",
    "Accept Hosted",
    "Accept.js",
    "Accept Customer",
    "AIM",
    "ANET API",
    "Simple Checkout",
    "Relay Response",
    "Silent Post",
    "ARB",
}

IDENTIFIED_PRODUCTS = {
    "SIM",
    "DPM",
    "SIM and DPM",
    "Accept Hosted",
    "Accept.js",
    "AIM",
    "ANET API",
    "Simple Checkout",
    "Silent Post",
    "Relay Response",
    "Reporting",
    "Accept Customer",
    "ARB",
}

HOSTED_CLAIMS = {"SIM", "DPM", "Accept Hosted", "Accept.js"}
DIRECT_CLAIMS = {"AIM", "ANET API"}
POINTER_CLAIMS = {"Simple Checkout"}

CARD_ENTRY_CLAIMS = (
    ("on an authorize.net page", "hosted"),
    ("authorize.net page", "hosted"),
    ("anet page", "hosted"),
    ("card fields on your page", "card_on_page"),
    ("card fields", "card_on_page"),
    ("on your page", "card_on_page"),
    ("on your server", "direct_api"),
    ("payment button or link", "simple_checkout"),
    ("payment button", "simple_checkout"),
    ("payment link", "simple_checkout"),
)

NOT_SURE = {"not sure", "unsure", "unknown", "don't know", "do not know"}
YES_ASSESSMENT = {"yes", "y", "true", "want", "assess", "assessment"}


def _text(value: Any) -> str:
    if isinstance(value, list):
        return ", ".join(str(item) for item in value)
    return str(value or "").strip()


def _norm(value: Any) -> str:
    return " ".join(_text(value).lower().replace("_", " ").replace("-", " ").split())


def _alias_in(token: str, lowered: str) -> bool:
    return bool(re.search(rf"(?<![a-z0-9]){re.escape(token)}(?![a-z0-9])", lowered))


def wants_move_assessment(answers: dict[str, Any] | None) -> bool:
    answers = answers or {}
    raw = _norm(
        answers.get("wants_assessment")
        or answers.get("move_assessment")
        or answers.get("still_wants_assessment")
        or ""
    )
    return raw in YES_ASSESSMENT


def claimed_products(answers: dict[str, Any] | None) -> list[str]:
    answers = answers or {}
    found: list[str] = []
    named = _text(answers.get("product") or "")
    if named in NAMED_PRODUCTS:
        found.append(named)
    alias = CLAIM_PRODUCT_ALIASES.get(_norm(answers.get("product") or ""), "")
    if alias and alias not in found:
        found.append(alias)
    raw = _text(answers.get("q_product_names") or "")
    if raw and _norm(raw) not in NOT_SURE:
        lowered = _norm(raw)
        for token, product in CLAIM_PRODUCT_ALIASES.items():
            if _alias_in(token, lowered) and product not in found:
                found.append(product)
    return found


def claimed_shape(answers: dict[str, Any] | None) -> str:
    answers = answers or {}
    entry = _norm(answers.get("q_card_entry") or "")
    if entry and entry not in NOT_SURE:
        for alias, shape in CARD_ENTRY_CLAIMS:
            if alias in entry:
                return shape
    products = claimed_products(answers)
    if any(item in HOSTED_CLAIMS for item in products):
        return "hosted"
    if any(item in DIRECT_CLAIMS for item in products):
        return "direct_api"
    if any(item in POINTER_CLAIMS for item in products):
        return "simple_checkout"
    return ""


def claimed_product(answers: dict[str, Any] | None) -> str:
    """Return a named product claim. A card-entry shape does not invent a product name."""
    products = claimed_products(answers)
    payment = [item for item in products if item not in {"Accept Customer", "ARB"}]
    if payment:
        return payment[0]
    if products:
        return products[0]
    return ""


def questionnaire_complete(answers: dict[str, Any] | None) -> bool:
    """True only when every asked questionnaire item has an answer, plus a named product or shape."""
    answers = answers or {}
    if not (claimed_product(answers) or claimed_shape(answers)):
        return False
    answered = {key for key, value in answers.items() if _text(value)}
    for qid, _text_q in QUESTIONNAIRE_QUESTIONS:
        if qid == "q_platform":
            plugin_answer = _norm(answers.get("q_plugin_or_custom") or "")
            if plugin_answer and not any(
                token in plugin_answer for token in ("plugin", "both", "cart", "platform")
            ):
                continue
        if qid not in answered:
            return False
    return True


def identification_failed(product: str) -> bool:
    return str(product or "").strip() not in IDENTIFIED_PRODUCTS


def needs_questionnaire(
    product: str,
    facts: dict[str, Any] | None = None,
    companions: list[dict[str, Any]] | None = None,
    answers: dict[str, Any] | None = None,
    *,
    wants_assessment: bool = False,
    has_signal: bool = False,
) -> bool:
    """True only when tools cannot identify the integration or solution."""
    facts = facts or {}
    answers = answers or {}
    companions = companions if companions is not None else list(facts.get("companions") or [])
    code_product = str(facts.get("code_product") or product or "").strip() or "unidentified"
    claimed = claimed_product(answers)
    if (
        code_product in IDENTIFIED_PRODUCTS
        and claimed
        and claimed not in {code_product, "Accept Customer"}
        and not (code_product == "SIM and DPM" and claimed in {"SIM", "DPM"})
    ):
        return True
    if code_product in IDENTIFIED_PRODUCTS:
        return False
    assessment = wants_assessment or wants_move_assessment(answers)
    # Accept Customer is named from code. Identification succeeded.
    # CIM acknowledgment is asked separately. Do not treat that as failed identification.
    if code_product == "Accept Customer":
        return False
    if code_product in {"unidentified", ""}:
        if has_signal or companions or facts.get("plugin_method_unnamed"):
            return True
        return bool(assessment)
    return False


def questionnaire_questions(
    product: str,
    facts: dict[str, Any] | None,
    answers: dict[str, Any] | None,
    *,
    has_signal: bool = False,
) -> list[dict[str, Any]]:
    answers = answers or {}
    facts = facts or {}
    if not needs_questionnaire(product, facts, answers=answers, has_signal=has_signal):
        return []
    answered = {key for key, value in answers.items() if _text(value)}
    questions: list[dict[str, Any]] = []
    for qid, text in QUESTIONNAIRE_QUESTIONS:
        if qid in answered:
            continue
        if qid == "q_platform":
            plugin_answer = _norm(answers.get("q_plugin_or_custom") or "")
            if plugin_answer and not any(token in plugin_answer for token in ("plugin", "both", "cart", "platform")):
                continue
        questions.append({"id": qid, "question": text, "required": True, "claim": True})
    return questions


def claim_conflict(code_product: str, answers: dict[str, Any] | None) -> str:
    claimed = claimed_product(answers)
    code_product = str(code_product or "").strip()
    if not claimed or claimed == "Accept Customer" or code_product not in IDENTIFIED_PRODUCTS:
        return ""
    if claimed in {code_product, "Accept Customer"}:
        return ""
    if code_product == "SIM and DPM" and claimed in {"SIM", "DPM"}:
        return ""
    return claimed


def claim_conflict_reply(code_product: str, claimed: str) -> str:
    return "\n".join(
        [
            "# Identification conflict",
            "",
            "The code and a user claim disagree. Stop and show both. Do not pick for the user.",
            "",
            f"- Code signal: `{code_product}`",
            f"- User claim: `{claimed}` (user claim, not a code signal)",
            "",
            "Ask which one is current. Do not treat the questionnaire answer as a code signal.",
            "Do not invent a destination while this conflict is open.",
        ]
    )


def claim_lines(product: str, answers: dict[str, Any] | None) -> list[str]:
    answers = answers or {}
    lines: list[str] = []
    claimed = claimed_product(answers)
    if claimed:
        lines.append(f"- User claim: `{claimed}` (user claim, not a code signal)")
    shape = claimed_shape(answers)
    if shape:
        lines.append(f"- Claimed card-entry shape: `{shape}` (user claim, not a code signal)")
    conflict = claim_conflict(product, answers)
    if conflict:
        lines.append("- Code and the user claim disagree. Stop and show both.")
    return lines


def effective_product(code_product: str, answers: dict[str, Any] | None) -> tuple[str, str]:
    """Return (product, source). source is code, claim, or unidentified.

    A hosted card-entry shape or an Accept Customer claim does not invent SIM.
    """
    code_product = str(code_product or "").strip() or "unidentified"
    if claim_conflict(code_product, answers):
        return code_product, "conflict"
    if code_product in IDENTIFIED_PRODUCTS:
        return code_product, "code"
    claimed = claimed_product(answers)
    if claimed:
        return claimed, "claim"
    return code_product, "unidentified"


def lock_for_claim(answers: dict[str, Any] | None) -> str:
    product = claimed_product(answers)
    shape = claimed_shape(answers)
    if product == "Accept Customer":
        return "tms"
    if product == "ARB":
        return "subscriptions"
    if product in HOSTED_CLAIMS or shape in {"hosted", "card_on_page"}:
        return "unified_checkout"
    if product in DIRECT_CLAIMS or shape == "direct_api":
        return "rest_api"
    if product in POINTER_CLAIMS or shape == "simple_checkout":
        return "pay_by_link"
    return ""


def saved_cards_claimed(answers: dict[str, Any] | None) -> bool:
    raw = _norm((answers or {}).get("q_saved_cards") or "")
    return raw in {"yes", "y", "true", "saved cards", "subscriptions", "cim", "arb"}


def walk_product(code_product: str, answers: dict[str, Any] | None) -> str:
    """Product used for destination start questions after a named claim."""
    product, source = effective_product(code_product, answers)
    if source == "claim":
        return product
    return str(code_product or "").strip() or "unidentified"

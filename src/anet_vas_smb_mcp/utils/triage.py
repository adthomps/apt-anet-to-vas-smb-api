"""Support triage: score free-text symptoms against troubleshooting topics.

The scorer reads topic ids, aliases, and per-topic keyword lists from the bundled
guidance catalog, adds a small synonym table, and returns topics ranked by score.
Replies built from it never repeat the user's text: only topic keys are echoed.
"""

from __future__ import annotations

import difflib
import re
from typing import Any, Iterable

# Phrases a support person or merchant may use, mapped to words the topic keywords use.
# The canonical form is appended to the text, so both spellings can score.
SYNONYMS: dict[str, str] = {
    "anet": "authorize.net",
    "authnet": "authorize.net",
    "auth.net": "authorize.net",
    "authorize net": "authorize.net",
    "authorizenet": "authorize.net",
    "money back": "refund",
    "give back": "refund",
    "reimburse": "refund",
    "credit the customer": "refund",
    "reverse": "void",
    "reversal": "void",
    "cancel the payment": "void",
    "autopay": "recurring",
    "auto-pay": "recurring",
    "rebill": "recurring",
    "monthly billing": "recurring",
    "membership": "subscription",
    "unauthorised": "unauthorized",
    "not authorized": "unauthorized",
    "auth error": "authentication failed",
    "time skew": "clock skew",
    "time drift": "clock skew",
    "clock drift": "clock skew",
    "hmac": "signature",
    "signature header": "http signature",
    "signature-based": "http signature",
    "notifications": "notification",
    "callback": "webhook",
    "target origin": "targetorigins",
    "allowed origin": "targetorigins",
    "capture_context": "capture context",
    "capturecontext": "capture context",
    "timed out": "expired",
    "timeout": "expired",
    "go-live": "after cutover",
    "go live": "after cutover",
    "since we moved": "after cutover",
    "after the move": "after cutover",
    "after we moved": "after cutover",
    "after migration": "after cutover",
    "before the cutover": "before cutover",
    "before migration": "before cutover",
}

OVERVIEW_KEYS = {"", "overview", "all", "list", "topics", "help"}

_SPECIFIC = re.compile(r"[0-9./\-]")


def normalize(text: str) -> str:
    """Lower-case, straighten quotes, collapse whitespace, and append synonym targets."""
    lowered = str(text or "").lower().replace("\u2019", "'").replace("\u2018", "'")
    lowered = " ".join(lowered.split())
    extra = [canon for phrase, canon in SYNONYMS.items() if _hit(phrase, lowered)]
    return lowered + (" " + " ".join(extra) if extra else "")


def _hit(phrase: str, text: str) -> bool:
    phrase = phrase.strip().lower()
    if not phrase:
        return False
    pattern = rf"(?<![a-z0-9]){re.escape(phrase)}(?:s|es|ed|d|ing)?(?![a-z0-9])"
    return re.search(pattern, text) is not None


def _weight(phrase: str) -> float:
    words = phrase.split()
    weight = 1.0 + 0.5 * (len(words) - 1)
    if _SPECIFIC.search(phrase):
        weight += 1.0
    return weight


def _id_forms(row: dict[str, Any]) -> set[str]:
    ident = str(row.get("id") or "").lower()
    forms = {ident, ident.replace("_", " "), ident.replace("_", "-")}
    for alias in row.get("aliases") or []:
        alias_l = str(alias).lower()
        forms.update({alias_l, alias_l.replace("_", " "), alias_l.replace(" ", "_")})
    return {f for f in forms if f}


def _plain(text: str) -> str:
    return " ".join(str(text or "").lower().split())


def score_topic(row: dict[str, Any], text: str, plain: str | None = None) -> float:
    """Score one topic against normalized text. `plain` is the text before synonyms."""
    raw = text.strip()
    if (plain if plain is not None else raw) in _id_forms(row):
        return 100.0
    score = 0.0
    ident_phrase = str(row.get("id") or "").lower().replace("_", " ")
    if ident_phrase and _hit(ident_phrase, raw):
        score += 3.0
    for alias in row.get("aliases") or []:
        alias_l = str(alias).lower()
        if _hit(alias_l, raw):
            score += 2.0 + _weight(alias_l)
    seen: set[str] = set()
    for keyword in row.get("keywords") or []:
        kw = str(keyword).lower()
        if kw in seen:
            continue
        seen.add(kw)
        if _hit(kw, raw):
            score += _weight(kw)
    return score


def rank_topics(symptom: str, rows: Iterable[dict[str, Any]]) -> list[tuple[float, dict[str, Any]]]:
    """Return (score, row) pairs with a positive score, best first; catalog order breaks ties."""
    text = normalize(symptom)
    plain = _plain(symptom)
    scored = []
    for index, row in enumerate(rows):
        value = score_topic(row, text, plain)
        if value > 0:
            scored.append((value, index, row))
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [(value, row) for value, _index, row in scored]


def best_topic_id(symptom: str, rows: Iterable[dict[str, Any]]) -> str:
    """Return the best topic id for a symptom, or an empty string when nothing scores."""
    ranked = rank_topics(symptom, rows)
    return str(ranked[0][1].get("id")) if ranked else ""


def topic_line(row: dict[str, Any]) -> str:
    return f"- `{row.get('id')}`: {row.get('description') or row.get('title')}"


def closest_names(needle: str, names: Iterable[str], limit: int = 5) -> list[str]:
    """Return up to `limit` names closest to `needle` (fuzzy, then substring, then token overlap)."""
    pool = [str(n) for n in names if str(n).strip()]
    lowered = {n.lower(): n for n in pool}
    key = str(needle or "").strip().lower()
    picked: list[str] = []

    def add(name: str) -> None:
        if name not in picked and len(picked) < limit:
            picked.append(name)

    for match in difflib.get_close_matches(key, list(lowered), n=limit, cutoff=0.5):
        add(lowered[match])
    tokens = [t for t in re.split(r"[^a-z0-9.]+", key) if len(t) >= 3]
    for low, name in lowered.items():
        if key and (key in low or low in key):
            add(name)
    for low, name in lowered.items():
        if any(t in low for t in tokens):
            add(name)
    if not picked:
        for match in difflib.get_close_matches(key, list(lowered), n=limit, cutoff=0.0):
            add(lowered[match])
    return picked[:limit]


def http_signature_answer_lines() -> list[str]:
    """Explicit refusal for an HTTP Signature request, with where JWT keys come from."""
    from anet_vas_smb_mcp.utils.catalog import load_guidance_catalog

    setup = load_guidance_catalog().get("jwt_setup") or {}
    portals = setup.get("portals") or {}
    from anet_vas_smb_mcp.utils.constants import PortalUrls

    sandbox = portals.get("sandbox") or PortalUrls.SANDBOX
    production = portals.get("production") or PortalUrls.PRODUCTION
    pages = [str(setup.get(key)) for key in ("p12_page", "shared_secret_page") if setup.get(key)]
    lines = [
        "## JWT only",
        "",
        "- This guide uses JWT only. Ask which JWT form to use.",
        f"- Create JWT keys in the VAS SMB portal for the same environment: Sandbox {sandbox} or Production {production}.",
        "- JWT forms: P12 certificate, shared secret key pair, or REST Client SDK. Choose one; none is assumed.",
        "- Key creation steps: `get_auth_guidance` with mode `p12`, `shared_secret`, or `rest_sdk`.",
    ]
    if pages:
        lines.append("- Official JWT pages: " + ", ".join(pages))
    return lines


def refund_branch_lines(env_label: str, host: str) -> list[str]:
    """Where a refund goes depends on which system took the payment."""
    from anet_vas_smb_mcp.utils.catalog import load_api_catalog

    refund = load_api_catalog().get("refund_path") or {}
    path = refund.get("path") or "/pts/v2/payments/{id}/refunds"
    method = refund.get("method") or "POST"
    lines = [
        "## Refund: where was the payment taken?",
        "",
        f"- Payment taken on VAS: `{method} {host}{path}` ({env_label}). {{id}} is the "
        f"{refund.get('id_from') or 'transaction ID returned in the capture or sale response'}.",
        "- Payment taken on Authorize.Net (before cutover): refund or void it on Authorize.Net, in the "
        "Merchant Interface or with the Authorize.Net API transaction type `refundTransaction` "
        "(`voidTransaction` before settlement). Never send it to VAS `/refunds`; VAS does not know that transaction.",
        "- Keep the Authorize.Net refund/void-only path until the refund window for the last Authorize.Net "
        "payment closes. New charges never go to Authorize.Net.",
        "- This MCP does not send the refund.",
    ]
    if refund.get("source"):
        lines.append(f"- Official VAS refund page: {refund.get('source')}")
    lines.append("")
    return lines

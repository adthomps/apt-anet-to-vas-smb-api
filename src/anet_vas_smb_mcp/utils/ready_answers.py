"""One answer set and ready bit for plan, catalog, templates, and replacement checks.

Free-text that is not a normalized value does not clear a required ask.
clientVersion defaults to omit. Optional pins are MAJOR or MAJOR.MINOR only.
"""

from __future__ import annotations

import hashlib
import ipaddress
import re
from typing import Any
from urllib.parse import urlparse

CLIENT_VERSION_OMIT = "omit"
CLIENT_VERSION_PIN = re.compile(r"^[0-9]+(?:\.[0-9]+)?$")
CLIENT_VERSION_REJECT = {
    "exclude",
    "excluded",
    "omit",
    "none",
    "default",
    "latest",
    "n/a",
    "na",
    "no",
    "skip",
}
LOCALE_TAG = re.compile(r"^[A-Za-z]{2}(?:[_-][A-Za-z]{2})?$")
LANGUAGE_WORDS = {
    "english",
    "spanish",
    "french",
    "german",
    "japanese",
    "chinese",
    "portuguese",
    "italian",
}
ORIGIN_RUNTIME = re.compile(
    r"^(?:runtime|runtime rule|changing public https(?: origin)?|public https origin changes)$",
    re.I,
)
HTTP_ORIGIN = re.compile(r"https?://[^\s\"']+", re.I)
REQUEST_METHOD_UPPER = re.compile(
    r"""["']?request-method["']?\s*[:=]\s*["']?(GET|POST|PUT|PATCH|DELETE)\b"""
)
INVERTED_CLAIMS = (
    re.compile(r"\biss\b.{0,40}\b(?:key id|key_id|api key id|kid)\b", re.I),
    re.compile(r"\bkid\b.{0,40}\b(?:org id|organization id|merchant id|iss)\b", re.I),
    re.compile(r"org(?:anization)? id.{0,30}\bkid\b", re.I),
    re.compile(r"key id.{0,30}\biss\b", re.I),
)
DIGEST_MISMATCH = re.compile(
    r"digest (?:does not|doesn't|did not) match|digest mismatch|wrong digest",
    re.I,
)
MLE_LOCK_DRIFT = re.compile(
    r"mle is optional|skip mle|mle (?:can|may) be skipped|plain(?:-body| body)?(?: sandbox)? 201|"
    r"201 (?:means|shows) (?:mle|encryption) (?:is not|isn't) required|"
    r"sandbox 201.{0,40}(?:skip|optional|not required)",
    re.I,
)


def _text(value: Any) -> str:
    if isinstance(value, list):
        return ", ".join(str(item) for item in value)
    return str(value or "").strip()


def normalize_client_version(value: Any) -> tuple[str, str]:
    """Return (status, stored). status is omit, pin, or invalid."""
    text = _text(value)
    if not text:
        return "omit", CLIENT_VERSION_OMIT
    lowered = text.lower()
    if lowered in {"omit", "default"}:
        # Omit is the default, not a pin. Free-text omit tokens stay invalid.
        return "omit", CLIENT_VERSION_OMIT
    if lowered in CLIENT_VERSION_REJECT or not CLIENT_VERSION_PIN.fullmatch(text):
        return "invalid", text
    return "pin", text


def normalize_locale(value: Any) -> tuple[str, str]:
    text = _text(value)
    if not text:
        return "missing", ""
    if text.strip().lower() in LANGUAGE_WORDS:
        return "invalid", text
    if not LOCALE_TAG.fullmatch(text):
        return "invalid", text
    language, _, region = text.replace("-", "_").partition("_")
    tag = language.lower()
    if region:
        tag = f"{tag}_{region.upper()}"
    return "ok", tag


def _hostname_is_ip(host: str) -> bool:
    try:
        ipaddress.ip_address(host.strip("[]"))
        return True
    except ValueError:
        return False


NON_PAGE_ORIGIN_HOSTS = (
    "registry.npmjs.org",
    "registry.yarnpkg.com",
    "npmjs.org",
    "npmjs.com",
    "pypi.org",
    "files.pythonhosted.org",
    "repo.maven.apache.org",
    "repo1.maven.org",
    "rubygems.org",
    "packagist.org",
    "nuget.org",
    "crates.io",
    "proxy.golang.org",
    "github.com",
    "githubusercontent.com",
    "cdn.jsdelivr.net",
    "unpkg.com",
    "cdnjs.cloudflare.com",
)


def origin_host_is_registry(host: str) -> bool:
    hostname = (host or "").strip().lower().rstrip(".")
    return any(hostname == blocked or hostname.endswith("." + blocked) for blocked in NON_PAGE_ORIGIN_HOSTS)


def normalize_origin(value: Any) -> tuple[str, str]:
    text = _text(value)
    if not text:
        return "missing", ""
    if ORIGIN_RUNTIME.fullmatch(text):
        return "runtime", "changing public https origin is a runtime rule"
    parsed = urlparse(text)
    if parsed.scheme != "https" or not parsed.netloc:
        return "invalid", text
    host = parsed.hostname or ""
    if not host or _hostname_is_ip(host) or origin_host_is_registry(host):
        return "invalid", text
    # A one-label host such as https://local is a test fixture, not a page origin.
    if host.lower() != "localhost" and "." not in host:
        return "invalid", text
    if parsed.path not in {"", "/"} or parsed.query or parsed.fragment:
        return "invalid", text
    return "ok", f"https://{parsed.netloc}"


KNOWN_PAYMENT_TYPES = {
    "PANENTRY",
    "SRC",
    "GOOGLEPAY",
    "APPLEPAY",
    "CHECK",
    "CLICKTOPAY",
    "PAZE",
    "PAYPAL",
}


def normalize_page_url(value: Any) -> tuple[str, str]:
    """Receipt and cancel URLs must be https with a hostname. A path is allowed."""
    text = _text(value)
    if not text:
        return "missing", ""
    parsed = urlparse(text)
    if parsed.scheme != "https" or not parsed.netloc:
        return "invalid", text
    host = parsed.hostname or ""
    if not host or _hostname_is_ip(host):
        return "invalid", text
    return "ok", text


def normalize_payment_types(value: Any) -> tuple[str, str]:
    if isinstance(value, list):
        parts = [str(item).strip() for item in value if str(item).strip()]
    else:
        parts = [part.strip() for part in re.split(r"[,;\s]+", _text(value)) if part.strip()]
    if not parts:
        return "missing", ""
    normalized: list[str] = []
    for part in parts:
        token = part.upper().replace(" ", "").replace("-", "").replace("_", "")
        aliases = {"CLICKTOPAY": "SRC", "ECHECK": "CHECK", "ACH": "CHECK"}
        token = aliases.get(token, token)
        if token not in KNOWN_PAYMENT_TYPES and token != "SRC":
            return "invalid", _text(value)
        if token not in normalized:
            normalized.append("SRC" if token == "CLICKTOPAY" else token)
    return "ok", ", ".join(normalized)


def origin_in_text(blob: str) -> list[str]:
    return HTTP_ORIGIN.findall(blob or "")


def jwt_claim_flags(blob: str) -> list[str]:
    flags: list[str] = []
    text = blob or ""
    if REQUEST_METHOD_UPPER.search(text):
        flags.append("JWT request-method is uppercase. The claim must be lowercase, such as post.")
    for pattern in INVERTED_CLAIMS:
        if pattern.search(text):
            flags.append(
                "JWT claims are inverted. Sandbox Org ID is `iss`. Sandbox Key ID is `kid`."
            )
            break
    digest_flag = "JWT digest does not match the exact request body."
    if DIGEST_MISMATCH.search(text):
        flags.append(digest_flag)
    digest = re.search(r"""["']digest["']\s*[:=]\s*["']([^"']+)["']""", text)
    body = re.search(r"""(?:request body|body)\s*[:=]\s*(\{.*\})""", text, re.S)
    if digest and body:
        expected = hashlib.sha256(body.group(1).encode("utf-8")).digest()
        import base64

        encoded = base64.b64encode(expected).decode("ascii")
        if digest.group(1) not in {encoded, expected.hex()} and digest_flag not in flags:
            flags.append(digest_flag)
    return flags


def origin_flags(blob: str, answers: dict[str, Any] | None = None) -> list[str]:
    flags: list[str] = []
    answers = answers or {}
    answered = _text(answers.get("origin") or answers.get("targetOrigins") or answers.get("https_origin"))
    if answered:
        status, _stored = normalize_origin(answered)
        if status == "invalid":
            flags.append(
                "Origin is not a usable https hostname. Use https, a hostname not an IP, "
                "https://localhost, or a changing public https origin runtime rule."
            )
    for origin in origin_in_text(blob):
        cleaned = origin.rstrip(".,);")
        parsed = urlparse(cleaned)
        if parsed.path not in {"", "/"}:
            continue
        status, _stored = normalize_origin(cleaned)
        if status == "invalid":
            flags.append(f"Origin `{cleaned}` is not a usable https hostname.")
    return flags


def mle_lock_flags(blob: str) -> list[str]:
    if MLE_LOCK_DRIFT.search(blob or ""):
        return [
            "MLE treatment disagrees with the lock. Optional request and response MLE stays "
            "required ahead of March 1, 2027. A plain Sandbox 201 does not change that lock."
        ]
    return []


def answer_status(key: str, value: Any) -> tuple[bool, str]:
    """True when the value is a normalized answer for that key."""
    text = _text(value)
    if not text:
        return False, ""
    lowered = key.strip().lower()
    if lowered in {"client_version", "clientversion"}:
        status, stored = normalize_client_version(text)
        return status in {"omit", "pin"}, stored
    if lowered == "locale":
        status, stored = normalize_locale(text)
        return status == "ok", stored
    if lowered in {"origin", "targetorigins", "https_origin"}:
        status, stored = normalize_origin(text)
        return status in {"ok", "runtime"}, stored
    if lowered in {"receipt_url", "cancel_url", "return_url"}:
        status, stored = normalize_page_url(text)
        return status == "ok", stored
    if lowered in {"allowedpaymenttypes", "allowed_payment_types", "payment_types"}:
        status, stored = normalize_payment_types(value)
        return status == "ok", stored
    if lowered in {"jwt_form", "auth_mode"}:
        from anet_vas_smb_mcp.services.jwt_auth import normalize_jwt_form

        form = normalize_jwt_form(text)
        return (True, form) if form else (False, text)
    if lowered in {"country"}:
        return bool(re.fullmatch(r"[A-Za-z]{2}", text)), text.upper()
    if lowered in {
        "add_payment_types",
        "save_credentials",
        "payer_auth",
        "send_receipt_email",
        "partner_integration",
    }:
        key_text = text.lower()
        if key_text in {"yes", "y", "true"}:
            return True, "yes"
        if key_text in {"no", "n", "false"}:
            return True, "no"
        return False, text
    if lowered == "fulfillment_needs_webhook":
        key_text = text.lower()
        if key_text in {"wait", "webhook", "yes", "no"}:
            return True, "webhook" if key_text in {"webhook", "yes"} else "wait"
        return False, text
    if lowered in {"checkout_layout", "layout"}:
        key_text = text.lower().replace("_", " ").replace("-", " ")
        aliases = {
            "embedded": "embedded",
            "embed": "embedded",
            "embedded widget": "embedded",
            "widget": "embedded",
            "pay button": "pay_button",
            "paybutton": "pay_button",
            "button": "pay_button",
            "card fields": "card_fields",
            "cardfields": "card_fields",
            "fields": "card_fields",
        }
        layout = aliases.get(key_text)
        if layout:
            return True, layout
        return False, text
    return True, text


def normalize_answer_set(answers: dict[str, Any] | None) -> dict[str, Any]:
    raw = answers or {}
    stored: dict[str, str] = {}
    invalid: dict[str, str] = {}
    ready_keys: set[str] = set()
    for key, value in raw.items():
        name = str(key).strip()
        if not name:
            continue
        ok, stored_value = answer_status(name, value)
        if ok:
            stored[name] = stored_value
            ready_keys.add(name.lower())
        elif _text(value):
            invalid[name] = _text(value)
    version_status, version_value = normalize_client_version(
        raw.get("client_version") or raw.get("clientVersion") or ""
    )
    if version_status == "omit" and "client_version" not in invalid and "clientversion" not in {
        key.lower() for key in invalid
    }:
        stored.setdefault("client_version", CLIENT_VERSION_OMIT)
    return {
        "stored": stored,
        "invalid": invalid,
        "ready_keys": ready_keys,
        "client_version_status": version_status,
        "client_version": version_value if version_status != "invalid" else "",
    }


def ready_bit(
    product: str,
    facts: dict[str, Any],
    answers: dict[str, Any],
    open_questions: list[dict[str, Any]],
) -> bool:
    state = normalize_answer_set(answers)
    if state["invalid"]:
        return False
    if product == "unidentified":
        return False
    if any(
        item.get("required") or str(item.get("stage") or "start") == "start"
        for item in open_questions
    ):
        return False
    return True


def ready_lines(answers: dict[str, Any], facts: dict[str, Any] | None = None) -> list[str]:
    state = normalize_answer_set(answers)
    facts = facts or {}
    version_status = state["client_version_status"]
    version = state["client_version"] or CLIENT_VERSION_OMIT
    lines = [
        f"- Ready answers: clientVersion `{version}` ({'pin' if version_status == 'pin' else 'omit by default'}).",
        "- Optional MLE stays required ahead of March 1, 2027. A plain Sandbox 201 does not change that lock.",
        "- JWT claims: Sandbox Org ID is `iss`. Sandbox Key ID is `kid`. `request-method` is lowercase. Digest matches the exact body.",
    ]
    stored = {str(key).strip().lower(): value for key, value in state["stored"].items()}
    invalid = {str(key).strip().lower() for key in state["invalid"]}
    locale = stored.get("locale")
    if locale:
        lines.append(f"- Locale tag: `{locale}`.")
    elif "locale" in invalid:
        lines.append("- Locale is not a tag. Confirm a locale tag such as `en_US`. Do not store the language word.")
    origin = stored.get("origin") or stored.get("targetorigins") or stored.get("https_origin")
    if origin:
        lines.append(f"- Origin: `{origin}`.")
    elif any(key in invalid for key in ("origin", "targetorigins", "https_origin")):
        lines.append("- Origin is not ready. Use https, a hostname, https://localhost, or a runtime rule.")
    country = facts.get("country") or state["stored"].get("country")
    if country:
        lines.append(f"- Country: `{country}`.")
    if state["invalid"]:
        names = ", ".join(f"`{name}`" for name in sorted(state["invalid"]))
        lines.append(f"- Unnormalized answers stay open: {names}.")
    return lines


def jwt_teaching_lines() -> list[str]:
    return [
        "- Sandbox Org ID is the JWT `iss` claim. Sandbox Key ID is the JWT `kid` claim. Do not invert those claims.",
        "- Sandbox Shared Secret signs the JWT.",
        "- `request-method` is lowercase, such as `post`. Digest matches the exact request body.",
        "- A P12 file is not the PEM the app reads. This MCP does not read secret files.",
        "- Create or name the REST-API Response MLE key when encryption is used.",
    ]

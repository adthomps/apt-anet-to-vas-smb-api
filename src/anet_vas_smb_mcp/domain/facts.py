"""Collect checkout, origin, language, and store facts from excerpts.

Guidance only. This module does not send a payment or invent merchant values.
"""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlparse

from anet_vas_smb_mcp.domain.common import detect_jwt_form
from anet_vas_smb_mcp.domain.parsing import _parse_answers, _parse_files
from anet_vas_smb_mcp.domain.platforms import detect_platforms
from anet_vas_smb_mcp.utils.multitenant import detect_multi_tenant
from anet_vas_smb_mcp.utils.ready_answers import (
    NON_PAGE_ORIGIN_HOSTS,
    normalize_origin,
    normalize_page_url,
)
from anet_vas_smb_mcp.utils.scan import code_blob as scan_code_blob
from anet_vas_smb_mcp.utils.scan import (
    code_items,
    detect_environment,
    detect_languages,
    detect_secret_stores,
    doc_items,
    inside_not_present_list,
    is_doc_path,
    is_expectation_path,
    live_fact_blob,
    live_items,
    locate,
    strip_absence_assertions,
    strip_comments,
)
from anet_vas_smb_mcp.utils.scan import fact_blob as scan_fact_blob

PARTNER_SIGNALS = (
    r"solutionId",
    r"solution_id",
    r"VAS_SMB_SOLUTION_ID",
    r"technology partner",
    r"tech partner",
    r"independent software vendor",
    # Authorize.Net solution id (SDK, XML): a partner signal, but not the VAS solutionId value.
    r"solution\.id\b",
    r"\bsetSolution\b",
    r"<solution>\s*<id>",
)


_NEGATION_BEFORE = re.compile(
    r"(?:"
    r"\bno\b|\bnot\b|\bwithout\b|\bnever\b|\babsent\b|"
    r"not[_ ]present|not[_ ]shown|"
    r"does\s+not\s+(?:show|have|include|use)|"
    r"do\s+not\s+(?:add|treat|count)"
    r")"
    r"(?:\s+(?:an?|the))?"
    r"[\s\"':=\-]*$",
    re.I,
)


_NEGATION_AFTER = re.compile(
    r"^(?:\s+\w+){0,4}[\s\"']*(?:is\s+|are\s+)?(?:not\s+present|not\s+shown|absent|missing)\b",
    re.I,
)


SECRET_STORE_SIGNALS = (
    ("Cloudflare Worker env bindings", r"async\s+fetch\s*\(\s*request\s*,\s*env\b|\benv\.(?:ANET_|VAS_|DEMO_)"),
    (".dev.vars", r"(?i)(?<![.\w])\.dev\.vars(?!\.example)\b"),
    ("Worker secrets", r"(?i)worker secrets"),
    (".env", r"(?i)(?:load_dotenv|python-dotenv|dotenv\.config|(?<![.\w])\.env\b)"),
    ("process environment variables", r"process\.env\b|os\.environ\b|os\.getenv\b|System\.getenv\b|Environment\.GetEnvironmentVariable"),
    ("Kubernetes secrets", r"secretKeyRef|valueFrom:\s*secret"),
    ("AWS Secrets Manager", r"(?i)secretsmanager|secrets manager"),
    ("Azure Key Vault", r"(?i)key vault|DefaultAzureCredential"),
)


FIELD_PATTERNS = {
    "x_login": r"\bx_login\b",
    "x_amount": r"\bx_amount\b",
    "x_currency_code": r"\bx_currency_code\b",
    "x_type": r"\bx_type\b",
    "x_method": r"\bx_method\b",
    "x_fp_hash": r"\bx_fp_hash\b",
    "x_fp_sequence": r"\bx_fp_sequence\b",
    "x_fp_timestamp": r"\bx_fp_timestamp\b",
    "x_relay_response": r"\bx_relay_response\b",
    "x_relay_url": r"\bx_relay_url\b",
    "x_description": r"\bx_description\b",
    "x_invoice_num": r"\bx_invoice_num\b",
    "x_po_num": r"\bx_po_num\b",
    "x_cust_id": r"\bx_cust_id\b",
    "x_line_item": r"\bx_line_item\b",
    "x_email": r"\bx_email\b",
    "x_email_customer": r"\bx_email_customer\b",
    "x_receipt_link_url": r"\bx_receipt_link_url\b",
    "x_cancel_url": r"\bx_cancel_url\b",
    "x_logo_url": r"\bx_logo_url\b",
    "x_tax": r"\bx_tax\b",
    "x_freight": r"\bx_freight\b",
    "x_duty": r"\bx_duty\b",
    "x_card_num": r"\bx_card_num\b",
    "x_card_code": r"\bx_card_code\b",
    "x_exp_date": r"\bx_exp_date\b",
    "x_address": r"\bx_address\b",
    "x_city": r"\bx_city\b",
    "x_state": r"\bx_state\b",
    "x_zip": r"\bx_zip\b",
    "x_country": r"\bx_country\b",
    "x_ship_to_address": r"\bx_ship_to_address\b",
    "x_ship_to_zip": r"\bx_ship_to_zip\b",
}


VALUE_PATTERNS = {
    "x_amount": r"""x_amount["']?\s*[:=]\s*["']?([0-9]+(?:\.[0-9]+)?)""",
    "x_currency_code": r"""x_currency_code["']?\s*[:=]\s*["']([A-Za-z]{3})["']""",
    "x_type": r"""x_type["']?\s*[:=]\s*["']([A-Z_]+)["']""",
    "x_method": r"""x_method["']?\s*[:=]\s*["']([A-Z]+)["']""",
    "x_relay_response": r"""x_relay_response["']?\s*[:=]\s*["']?(TRUE|FALSE|true|false)""",
    "x_relay_url": r"""x_relay_url["']?\s*[:=]\s*["'](https?://[^"']+)["']""",
    "x_description": r"""x_description["']?\s*[:=]\s*["']([^"']+)["']""",
    "x_invoice_num": r"""x_invoice_num["']?\s*[:=]\s*["']([^"']+)["']""",
    "x_receipt_link_url": r"""x_receipt_link_url["']?\s*[:=]\s*["'](https://[^"']+)["']""",
    "x_cancel_url": r"""x_cancel_url["']?\s*[:=]\s*["'](https://[^"']+)["']""",
    "x_country": r"""x_country["']?\s*[:=]\s*["']([A-Za-z]{2})["']""",
    "x_email": r"""x_email["']?\s*[:=]\s*["']([^"']+@[^"']+)["']""",
    "x_zip": r"""x_zip["']?\s*[:=]\s*["']([^"']+)["']""",
}

# Sample demos and some merchant trees write name-value pairs as arrays:
# ["x_type", "AUTH_CAPTURE"]. Carry the shown value. Do not invent one.
ARRAY_VALUE_PATTERNS = {
    "x_amount": r"""\[\s*["']x_amount["']\s*,\s*["']([0-9]+(?:\.[0-9]+)?)["']""",
    "x_currency_code": r"""\[\s*["']x_currency_code["']\s*,\s*["']([A-Za-z]{3})["']""",
    "x_type": r"""\[\s*["']x_type["']\s*,\s*["']([A-Z_]+)["']""",
    "x_method": r"""\[\s*["']x_method["']\s*,\s*["']([A-Z]+)["']""",
    "x_invoice_num": r"""\[\s*["']x_invoice_num["']\s*,\s*["']([^"']+)["']""",
    "x_email": r"""\[\s*["']x_email["']\s*,\s*["']([^"']+@[^"']+)["']""",
    "x_country": r"""\[\s*["']x_country["']\s*,\s*["']([A-Za-z]{2})["']""",
}


HTML_AMOUNT_PATTERNS = (
    r"""name\s*=\s*["']x_amount["'][^>]*value\s*=\s*["']([0-9]+(?:\.[0-9]+)?)["']""",
    r"""value\s*=\s*["']([0-9]+(?:\.[0-9]+)?)["'][^>]*name\s*=\s*["']x_amount["']""",
)


DYNAMIC_AMOUNT_ANSWERS = re.compile(r"(?i)\b(?:dynamic|from (?:the )?(?:cart|order|basket|checkout)|cart total|order total|computed|varies)\b")


def _amount_answer(answers: dict[str, Any]) -> tuple[str, str]:
    """(`dynamic` | `fixed` | ``, text) for an amount answer. "from cart total" is a valid answer."""
    raw = str(answers.get("amount") or "").strip()
    if not raw:
        return "", ""
    if DYNAMIC_AMOUNT_ANSWERS.search(raw):
        return "dynamic", raw
    return "fixed", raw


LANGUAGE_QUESTION = (
    "The source does not show the implementation language. "
    "Which language should the coding start use?"
)


def language_unanswered_reply() -> str:
    return "\n".join(
        [
            "# Language unanswered",
            "",
            f"- {LANGUAGE_QUESTION}",
            "- Pass a language, an answers language, or inventory excerpts that show one language.",
            "- A sample, a usual option, and silence are not answers. Do not assume Python.",
            "- Do not emit a coding sketch until the language is known.",
        ]
    )


def _unique_inventory_language(facts: dict[str, Any]) -> str:
    items = list(facts.get("items") or [])
    if items:
        detected = detect_languages(items)
        language = str(detected.get("language") or "").strip().lower()
        if language:
            return language
    return str(facts.get("language") or "").strip().lower()


def resolve_coding_language(
    language: str = "",
    files: str = "",
    answers: str = "",
    facts: dict[str, Any] | None = None,
) -> tuple[str, str]:
    """Return a language, or a question. Empty language means unanswered."""
    if language.strip():
        return language.strip().lower(), ""
    answer_map = _parse_answers(answers)
    if isinstance(answer_map, str):
        return "", answer_map
    answered = str(answer_map.get("language") or "").strip()
    if answered:
        return answered.lower(), ""
    if facts:
        found = _unique_inventory_language(facts)
        if found:
            return found, ""
    elif files.strip():
        parsed = _parse_files(files)
        if isinstance(parsed, str):
            return "", parsed
        usable = [item for item in parsed if not item.get("refused")]
        if usable:
            found = _unique_inventory_language(_collect_facts(usable))
            if found:
                return found, ""
    return "", language_unanswered_reply()


_NOTE_SUFFIXES = (".md", ".markdown", ".txt")


def _jwt_form_blob(items: list[dict[str, Any]]) -> str:
    """JWT form comes from payment or config code. Notes and runbooks are not a merchant answer."""
    parts: list[str] = []
    for item in items:
        path = str(item.get("path") or "").replace("\\", "/").lower()
        if path.endswith(_NOTE_SUFFIXES) or is_expectation_path(path):
            continue
        parts.append(str(item.get("excerpt") or ""))
    return "\n".join(parts)


def _collect_facts(items: list[dict[str, Any]]) -> dict[str, Any]:
    blob = "\n".join(str(item.get("excerpt") or "") for item in items)
    paths = [str(item.get("path") or "") for item in items]
    # Docs and prose (README, *.md, *.txt) are "mentioned in docs", never code signals.
    # Comments never become checkout facts: values come from code and config only.
    code_text = scan_code_blob(items)
    facts_text = scan_fact_blob(items)
    doc_paths = [str(item.get("path") or "") for item in doc_items(items)]
    signal_blob = _detection_blob(code_text)
    fact_signal_blob = _detection_blob(facts_text)
    fields_present = [name for name, pattern in FIELD_PATTERNS.items() if re.search(pattern, signal_blob)]
    watched_absent = [
        "x_currency_code",
        "x_description",
        "x_invoice_num",
        "x_line_item",
        "x_receipt_link_url",
        "x_cancel_url",
        "x_email_customer",
    ]
    values: dict[str, str] = {}
    for name, pattern in VALUE_PATTERNS.items():
        match = re.search(pattern, fact_signal_blob)
        if match:
            values[name] = match.group(1)
    for name, pattern in ARRAY_VALUE_PATTERNS.items():
        if name in values:
            continue
        match = re.search(pattern, fact_signal_blob)
        if match:
            values[name] = match.group(1)
    if "x_amount" not in values:
        for pattern in HTML_AMOUNT_PATTERNS:
            html_amount = re.search(pattern, facts_text, re.I)
            if html_amount:
                values["x_amount"] = html_amount.group(1)
                break
    if "x_amount" not in values:
        amount_match = re.search(r"""(?:DEMO_AMOUNT|amount)["']?\s*[:=]\s*["']([0-9]+\.[0-9]{2})["']""", facts_text)
        if amount_match:
            values["x_amount"] = amount_match.group(1)
        else:
            xml_amount = re.search(r"<amount>\s*([0-9]+(?:\.[0-9]+)?)\s*</amount>", facts_text, re.I)
            if xml_amount:
                values["x_amount"] = xml_amount.group(1)
            else:
                page_amount = re.search(
                    r"(?:Amount:?\s*|total(?:Amount)?\s*[:=]\s*|order[_ ]total\s*[:=]\s*|charge total\s*[:=]\s*)([0-9]+\.[0-9]{2})",
                    facts_text,
                    re.I,
                )
                if page_amount:
                    values["x_amount"] = page_amount.group(1)
    amount_locations = locate(items, DYNAMIC_AMOUNT, flags=0, limit=3)
    carried_amount = str(values.get("x_amount") or "").strip()
    if _zero_amount(carried_amount):
        values.pop("x_amount", None)
        carried_amount = ""
    amount_mode = ""
    if amount_locations:
        amount_mode = "dynamic"
        values.pop("x_amount", None)
    elif carried_amount:
        amount_mode = "fixed"
    currency = values.get("x_currency_code")
    currency_source = "form x_currency_code" if currency else ""
    if not currency:
        code_currency = re.search(
            r"""(?i)\bcurrency(?:_?code)?["']?\s*(?:[:=]|=>)\s*["']([A-Z]{3})["']""", facts_text
        )
        if code_currency and code_currency.group(1).upper() in KNOWN_CURRENCIES:
            currency = code_currency.group(1).upper()
            currency_source = "code or config value"
    if not currency:
        page_currency = re.search(r"\b(USD|EUR|GBP|CAD|AUD)\b", facts_text)
        if page_currency:
            currency = page_currency.group(1)
            currency_source = "page text"
    country = values.get("x_country", "").upper()
    country_source = "form x_country" if country else ""
    if not country:
        country_match = re.search(
            r"""(?:\bcountry\b|billTo\.country|orderInformation\.billTo\.country)["']?\s*(?:[:=]|=>)\s*["']([A-Za-z]{2})["']""",
            facts_text,
            re.I,
        )
        if not country_match:
            country_match = re.search(r"\bcountry\s+([A-Za-z]{2})\b", facts_text, re.I)
        if country_match:
            country = country_match.group(1).upper()
            country_source = "page or order code"
    locale = ""
    locale_match = re.search(
        r"""(?:\blocale\b|\blang(?:uage)?\b)["']?\s*[:=]\s*["']([A-Za-z]{2}(?:[_-][A-Za-z]{2})?)["']""",
        facts_text,
        re.I,
    )
    if locale_match:
        shown_locale = locale_match.group(1).replace("-", "_")
        # A language word such as en from html lang is not a Unified Checkout locale tag.
        if "_" in shown_locale:
            locale = shown_locale
    url_facts = live_fact_blob(items)
    origin = ""
    for host in re.findall(r"https://[A-Za-z0-9._:-]+", url_facts):
        host = host.rstrip(".-:")
        lowered_host = host.lower()
        if any(token in lowered_host for token in ("authorize.net", "visaacceptance.com", "cybersource.com")):
            continue
        hostname = (urlparse(host).hostname or "").lower()
        if any(hostname == blocked or hostname.endswith("." + blocked) for blocked in NON_PAGE_ORIGIN_HOSTS):
            continue
        status, stored = normalize_origin(host)
        if status == "ok":
            origin = stored
            break
    live_url_signal = _detection_blob(url_facts)
    receipt_match = re.search(VALUE_PATTERNS["x_receipt_link_url"], live_url_signal)
    cancel_match = re.search(VALUE_PATTERNS["x_cancel_url"], live_url_signal)
    receipt_url = _carried_page_url(receipt_match.group(1) if receipt_match else "")
    cancel_url = _carried_page_url(cancel_match.group(1) if cancel_match else "")
    if not receipt_url:
        match = re.search(RETURN_URL_CONFIG, url_facts)
        if match:
            receipt_url = _carried_page_url(match.group(1))
    if not cancel_url:
        match = re.search(CANCEL_URL_CONFIG, url_facts)
        if match:
            cancel_url = _carried_page_url(match.group(1))
    shape_blob = "\n".join(
        strip_comments(str(item.get("excerpt") or ""), str(item.get("path") or ""))
        for item in live_items(items)
        if not str(item.get("path") or "").lower().endswith(".css")
    )
    link_shape = _detect_link_shape(shape_blob)
    payer_auth_shown = bool(
        re.search(
            r"\b(?:cardholderAuthentication|payerAuthentication|3-D Secure|3DS|payer_authentication|AuthorizenetCardinal)\b",
            signal_blob,
            re.I,
        )
    )
    saved_cards_shown = bool(
        re.search(r"\b(?:createCustomerProfileRequest|customerProfileId|saved cards?|paymentProfile)\b", signal_blob, re.I)
    )
    receipt_email_shown = bool(
        "x_email_customer" in fields_present
        or re.search(r"\b(?:x_email_customer|email receipt|send.?receipt.?email)\b", signal_blob, re.I)
    )
    billing_fields = [
        name
        for name in ("x_address", "x_city", "x_state", "x_zip", "x_country")
        if name in fields_present
    ]
    billing_shown = bool(billing_fields) or bool(
        re.search(r"\b(?:billTo|billing address|x_zip|avsResultCode|Address Verification)\b", signal_blob, re.I)
    )
    email_shown = bool(
        {"x_email", "x_email_customer"} & set(fields_present)
        or re.search(
            r"\b(?:x_email|customer email|billTo\.email|customer\.email)\b",
            signal_blob,
            re.I,
        )
        or re.search(r"customer\s*:\s*\{[^}]*\bemail\b", signal_blob, re.I)
        or values.get("x_email")
    )
    cvv_shown = bool(
        "x_card_code" in fields_present
        or re.search(r"\b(?:x_card_code|cardCode|cvvResultCode|CVV2?)\b", signal_blob, re.I)
    )
    shipping_shown = bool(
        {"x_ship_to_address", "x_ship_to_zip"} & set(fields_present)
        or re.search(r"\b(?:x_ship_to_|shipTo|shipping address)\b", signal_blob, re.I)
    )
    hosts = sorted(set(re.findall(r"https://[A-Za-z0-9._:-]+(?:/[A-Za-z0-9._~:/?#\[\]@!$&'()*+,;=%-]*)?", blob)))
    langs = detect_languages(items)
    language = langs["language"]
    browser_language = langs["browser_language"]
    if not language and not langs["language_votes"]:
        # No server file or manifest: fall back to the path or page shape the client passed.
        joined_paths = " ".join(paths).lower()
        if re.search(r"\.(?:m|c)?js(?:\s|$)", joined_paths + " "):
            language = "javascript"
        elif re.search(r"\.py(?:\s|$)", joined_paths + " "):
            language = "python"
        elif browser_language:
            language = browser_language
    env = detect_environment(facts_text)
    environment = env["environment"]
    lowered_paths = [path.lower() for path in paths]
    server_routes = locate(items, SERVER_ROUTE, flags=0, limit=8)
    page = any(path.endswith(PAGE_SUFFIXES) or "index.html" in path for path in lowered_paths) or "amount:" in blob.lower()
    server = any(
        "index.js" in path or "fingerprint" in path or path.endswith(SERVER_SUFFIXES) for path in lowered_paths
    ) or "x_fp_hash" in fields_present or bool(server_routes)
    payment = (
        "x_amount" in fields_present
        or bool(values.get("x_amount"))
        or amount_mode == "dynamic"
        or bool(
            re.search(
                r"CatalogPayment\.aspx|getHostedProfilePageRequest|createTransactionRequest|x_tran_key",
                signal_blob,
                re.I,
            )
        )
    )
    notes_only = all(
        "notes" in path or path.endswith("readme.md") or is_doc_path(path) for path in lowered_paths
    ) and not payment
    relay = ""
    if values.get("x_relay_response"):
        relay = "off" if values["x_relay_response"].upper() == "FALSE" else "on"
    elif "x_relay_url" in fields_present:
        relay = "url present"
    card_inputs = bool(re.search(CARD_INPUT_SIGNALS, signal_blob, re.I))
    if language and not ANET_CODE_SIGNAL.search(_without_disabled_modules(facts_text)):
        # No Authorize.Net code: there is no integration language to report, unless a platform
        # (with or without its module) frames the repository.
        if not detect_platforms(code_text, paths):
            language = ""
            browser_language = ""

    # Per-tenant credentials only count when the excerpts hold Authorize.Net code.
    tenancy = detect_multi_tenant(items) if ANET_CODE_SIGNAL.search(facts_text) else {
        "multi_tenant": False, "locations": [], "onboarding": [], "solution_id": []
    }
    return {
        "blob": blob,
        "code_blob": code_text,
        "fact_blob": facts_text,
        "items": [dict(item) for item in items],
        "paths": paths,
        "doc_paths": doc_paths,
        "fields_present": fields_present,
        "fields_absent": [
            name
            for name in watched_absent
            if name not in fields_present
            and not (name == "x_receipt_link_url" and receipt_url)
            and not (name == "x_cancel_url" and cancel_url)
            and not (name == "x_currency_code" and currency_source == "code or config value")
        ],
        "server_routes": server_routes,
        "amount": values.get("x_amount", ""),
        "amount_mode": amount_mode,
        "amount_locations": amount_locations,
        "currency": currency or "",
        "currency_source": currency_source,
        "country": country or "",
        "country_source": country_source,
        "locale": locale,
        "origin": origin,
        "receipt_url": receipt_url,
        "cancel_url": cancel_url,
        "link_shape": link_shape,
        "payer_auth_shown": payer_auth_shown,
        "saved_cards_shown": saved_cards_shown,
        "receipt_email_shown": receipt_email_shown,
        "billing_shown": billing_shown,
        "billing_fields": billing_fields,
        "email_shown": email_shown,
        "email": values.get("x_email", ""),
        "cvv_shown": cvv_shown,
        "shipping_shown": shipping_shown,
        "x_type": values.get("x_type", "") or _sdk_sale_type(signal_blob),
        "x_method": values.get("x_method", ""),
        "relay": relay,
        "hosts": hosts,
        "language": language,
        "browser_language": browser_language,
        "environment": environment,
        "environment_source": env["environment_source"],
        "jwt_form": detect_jwt_form(_jwt_form_blob(items)),
        "card_inputs": card_inputs,
        "raw_card_on_server": bool(re.search(RAW_CARD_ON_SERVER, signal_blob)),
        "scan_complete": bool(page and server and payment and not notes_only),
        "truncated": any(item.get("truncated") for item in items),
        "redacted": any(item.get("redacted") for item in items),
        "values": values,
        "partner_shown": _detect_partner(items),
        "secret_stores": detect_secret_stores(facts_text, paths),
        "multi_tenant": tenancy["multi_tenant"],
        "multi_tenant_locations": tenancy["locations"],
        "multi_tenant_onboarding": tenancy["onboarding"],
        "anet_solution_id_locations": tenancy["solution_id"],
        "plugin_method_unnamed": False,
    }


SERVER_ROUTE = re.compile(
    r"\b(?:app|router|server|api)\.(?:get|post|put|patch|delete|all|use)\s*\(\s*['\"`]"
    r"|\[(?:Http(?:Get|Post|Put|Delete|Patch)|Route)(?:\(|\])"
    r"|@(?:\w+\.)?(?:route|get|post|put|delete|patch|api_view)\s*\("
    r"|\bpath\s*\(\s*['\"][^'\"]*['\"]\s*,"
    r"|@(?:Get|Post|Put|Delete|Patch|Request)Mapping\b|@RestController\b|@Controller\b"
    r"|\bRoute::(?:get|post|put|delete|any)\s*\("
    r"|^\s*(?:get|post|put|delete|patch)\s+['\"]/"
    r"|\bclass\s+\w+Controller\b|export\s+const\s+(?:action|loader)\b",
    re.M,
)


KNOWN_CURRENCIES = {"USD", "EUR", "GBP", "CAD", "AUD", "NZD", "JPY", "CHF", "SEK", "NOK", "DKK", "MXN", "SGD", "HKD"}


PAGE_SUFFIXES = (".html", ".htm", ".cshtml", ".razor", ".phtml", ".twig", ".tpl", ".liquid", ".vue", ".jsx", ".tsx")


SERVER_SUFFIXES = (".py", ".php", ".rb", ".java", ".kt", ".cs", ".go", ".ts", ".mjs", ".cjs")


CARD_INPUT_SIGNALS = (
    r"\bx_card_num\b|name=[\"']card|<input[^>]*\bid=[\"'](?:cardNumber|cardCode|card-number|card_number|ccnumber)[\"']"
    r"|\bcardData\s*=\s*\{|\bcardData\s*:\s*\{"
)


RAW_CARD_ON_SERVER = re.compile(
    r"setCardNumber\(\s*(?:req\.body|request\.|params|\$_POST|cardNumber\b|card_number\b)"
    r"|creditCard\s*=\s*CreditCardType\.new\(\s*card_number|CreditCardType\.new\(\s*card_number",
    re.I,
)


DYNAMIC_AMOUNT = re.compile(
    r"(?i)(?:set_?amount\s*\(\s*(?![\d\"'\s)])[$@A-Za-z_]"
    r"|\bamount\s*(?:=|:|=>)\s*(?![\d\"'\s])(?:\$|@|[A-Za-z_])"
    r"|x_amount[\"']?\s*,\s*(?:order|cart|quote)\.amount"
    r"|<amount>\s*\{|[{,]\s*amount\s*[,}]|\bamount\s*,\s*$)"
)


RETURN_URL_CONFIG = re.compile(
    r"""(?i)["']?(?:ReturnUrl|return_url|receipt_url|receiptUrl|x_receipt_link_url|successUrl|success_url)["']?\s*(?:[:=]|=>)\s*["'](https://[^"'\s]+)["']"""
)


CANCEL_URL_CONFIG = re.compile(
    r"""(?i)["']?(?:CancelUrl|cancel_url|cancelUrl|x_cancel_url)["']?\s*(?:[:=]|=>)\s*["'](https://[^"'\s]+)["']"""
)


_SALE_TYPE_SDK = (
    (re.compile(r"(?<![A-Za-z])auth_?capture_?transaction", re.I), "AUTH_CAPTURE"),
    (re.compile(r"(?<![A-Za-z])auth_?only_?transaction", re.I), "AUTH_ONLY"),
)


def _carried_page_url(value: str) -> str:
    """Keep an https receipt or cancel URL only when it is a real page URL."""
    text = str(value or "").strip()
    if not text:
        return ""
    status, stored = normalize_page_url(text)
    return stored if status == "ok" else ""


def _zero_amount(value: str) -> bool:
    text = str(value or "").strip()
    if not text:
        return False
    try:
        return float(text) == 0.0
    except ValueError:
        return False


def _detect_link_shape(text: str) -> str:
    """Button, link, or QR when live Simple Checkout code shows exactly one shape."""
    blob = str(text or "")
    qr = bool(re.search(r"\bqr[\s-]?code\b|\bqrcode\b|\bscan to pay\b|\bscan with a phone\b", blob, re.I))
    button = bool(
        re.search(
            r"buy now|payment button|website button|name\s*=\s*[\"']PrePage[\"']",
            blob,
            re.I,
        )
    )
    link = bool(
        re.search(
            r"payment link|linkSnippet|paymentUrl|"
            r"<a\b[^>]{0,200}(?:CatalogPayment\.aspx|LinkId)|"
            r"CatalogPayment\.aspx[\s\S]{0,400}LinkId",
            blob,
            re.I,
        )
    )
    if button and not qr:
        return "button"
    if qr and not button:
        return "qr"
    if link and not button and not qr:
        return "link"
    shown = [name for name, flag in (("button", button), ("link", link), ("qr", qr)) if flag]
    if len(shown) == 1:
        return shown[0]
    return ""


def _sdk_sale_type(blob: str) -> str:
    """Sale type from an SDK or JSON/XML transactionType (any case, enum constants included)."""
    found = [label for pattern, label in _SALE_TYPE_SDK if pattern.search(blob)]
    return found[0] if len(found) == 1 else ""


def _detection_blob(blob: str) -> str:
    """Remove a test assertion that a payment field is absent. Keep the rest of the line."""
    return strip_absence_assertions(blob)


_DISABLED_MODULE_LINE = re.compile(r"""(?im)^.*['"][A-Za-z0-9_\\/-]*authorize[A-Za-z0-9_\\/-]*['"]\s*(?:=>|:)\s*(?:0|false)\b.*$""")


ANET_CODE_SIGNAL = re.compile(
    r"authorize\.net|authorizenet|AuthorizeNet|net\\authorize|net\.authorize|AnetApi|\bx_login\b|\bx_tran_key\b"
    r"|transact\.dll|merchantAuthentication|\bANET_|silent_?post|\bx_(?:trans_id|response_code|relay_url|card_num|fp_hash)\b",
    re.I,
)


def _without_disabled_modules(blob: str) -> str:
    """Drop `'Magento_AuthorizenetX' => 0` lines: a disabled module is not an active integration."""
    return _DISABLED_MODULE_LINE.sub("", str(blob or ""))


def _code_detection_blob(facts: dict[str, Any]) -> str:
    raw = facts.get("code_blob") if "code_blob" in facts else facts.get("blob")
    return _detection_blob(_without_disabled_modules(str(raw or "")))


def _is_expectation_path(path: str) -> bool:
    """True for scoring or expectation files, which are not merchant partner evidence."""
    return is_expectation_path(path)


def _inside_not_present_list(text: str, start: int) -> bool:
    """True when ``start`` sits inside a JSON ``not_present`` array."""
    return inside_not_present_list(text, start)


def _partner_match_negated(text: str, start: int, end: int) -> bool:
    """True when the match is a negated mention, not a partner integration."""
    if _inside_not_present_list(text, start):
        return True
    prefix = text[max(0, start - 48) : start]
    if _NEGATION_BEFORE.search(prefix):
        return True
    suffix = text[end : min(len(text), end + 32)]
    return bool(_NEGATION_AFTER.search(suffix))


def _excerpt_shows_partner(text: str) -> bool:
    for pattern in PARTNER_SIGNALS:
        for match in re.finditer(pattern, text, re.I):
            if not _partner_match_negated(text, match.start(), match.end()):
                return True
    return False


def _detect_partner(items: list[dict[str, Any]]) -> bool:
    """Partner signals come from merchant code and config. Docs, scoring files, and negated mentions do not count."""
    for item in code_items(items):
        path = str(item.get("path") or "")
        if _is_expectation_path(path):
            continue
        text = strip_comments(str(item.get("excerpt") or ""), path)
        if _excerpt_shows_partner(text):
            return True
    return False


ECHECK_CODE_SIGNALS = (
    "bankAccount",
    "routingNumber",
    "accountNumber",
    "echeck",
    "eCheck",
    "x_bank_aba_code",
    "x_bank_acct_num",
    "x_bank_acct_type",
    "x_echeck_type",
)


def echeck_shown(facts: dict[str, Any] | None) -> bool:
    """True when code excerpts show ACH/eCheck bank-account signals. Docs do not count."""
    facts = facts or {}
    companions = facts.get("companions") or []
    if any(str(item.get("id") or "") == "eCheck" for item in companions):
        return True
    blob = _code_detection_blob(facts)
    if not blob:
        return False
    for signal in ECHECK_CODE_SIGNALS:
        if re.search(rf"(?i)(?<![A-Za-z0-9_]){re.escape(signal)}(?![A-Za-z0-9_])", blob):
            return True
    return False


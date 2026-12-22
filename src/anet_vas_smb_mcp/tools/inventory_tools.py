"""Inventory, open questions, migration plan, and replacement checks.

The client passes excerpts. This handler does not open a disk path and does
not call the network. Secret-looking values are redacted before they are
printed. Sample placeholders are not merchant answers.
"""

from __future__ import annotations

import json
import re
from typing import Any
from urllib.parse import urlparse

from anet_vas_smb_mcp import __version__
from anet_vas_smb_mcp.prompts import errors
from anet_vas_smb_mcp.prompts.security import LOGGING_RULE
from anet_vas_smb_mcp.services.jwt_auth import detect_jwt_form
from anet_vas_smb_mcp.utils.catalog import load_api_catalog, load_guidance_catalog
from anet_vas_smb_mcp.utils.constants import ApiHosts, PortalUrls
from anet_vas_smb_mcp.utils.destination import (
    conflict_reply,
    destination_conflict,
    destination_id,
    destination_lines,
    is_hosted_uc_product,
)
from anet_vas_smb_mcp.utils.destination import (
    locked_destination as locked_destination_text,
)
from anet_vas_smb_mcp.utils.multitenant import multi_tenant_plan_lines
from anet_vas_smb_mcp.utils.questionnaire import (
    QUESTIONNAIRE_IDS,
    claim_conflict,
    claim_conflict_reply,
    claim_lines,
    effective_product,
    questionnaire_questions,
)
from anet_vas_smb_mcp.utils.ready_answers import (
    jwt_claim_flags,
    jwt_teaching_lines,
    mle_lock_flags,
    normalize_answer_set,
    normalize_client_version,
    normalize_origin,
    normalize_page_url,
    normalize_payment_types,
    origin_flags,
    ready_bit,
    ready_lines,
)
from anet_vas_smb_mcp.utils.redact import mask_named_values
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
from anet_vas_smb_mcp.utils.skill_gates import (
    AUTH_PARAGRAPH,
    GATHER_TO_CHECK_TOOLS,
    identity_gate_lines,
    start_refusal,
)
from anet_vas_smb_mcp.utils.structured import maybe_append, summary_fields
from anet_vas_smb_mcp.utils.triage import http_signature_answer_lines
from anet_vas_smb_mcp.utils.untrusted import UNTRUSTED_SCAN_BANNER, quote_untrusted
from anet_vas_smb_mcp.utils.workstreams import (
    DATA_TRANSFER,
    detect_workstreams,
    files_lines,
    plugin_reads_gateway_name,
    question_stage,
    workstream_ids,
    workstream_sections,
)

EXCERPT_LIMIT = 12000
REDACTION = "<redacted>"

JWT_FORMS = {
    "p12": "P12 certificate",
    "certificate": "P12 certificate",
    "shared_secret": "shared secret key pair",
    "shared secret": "shared secret key pair",
    "rest_sdk": "REST Client SDK",
    "rest client sdk": "REST Client SDK",
    "sdk": "REST Client SDK",
}

HTTP_SIGNATURE_KEYS = {
    "http_signature",
    "signature",
    "shared_secret_headers",
    "http signature",
}

SECRET_PATH_NAMES = {
    ".dev.vars",
    ".env",
    ".p12",
    ".pem",
    ".key",
    ".pfx",
    "id_rsa",
    "id_dsa",
    ".npmrc",
    ".pypirc",
    ".netrc",
    "_netrc",
    ".git-credentials",
    ".htpasswd",
    ".pgpass",
}
SECRET_PATH_SUFFIXES = (
    ".p12",
    ".pem",
    ".key",
    ".pfx",
    ".env",
    ".crt",
    ".cer",
    ".der",
    ".p8",
    ".keystore",
    ".jks",
)
SECRET_PATH_PREFIXES = (".env", "id_rsa", "id_dsa", "id_ed25519", "id_ecdsa", "credentials", "secrets.")
# Config-like suffixes where a name containing "secret" means a secrets file.
SECRET_CONFIG_SUFFIXES = (
    "",
    ".yml",
    ".yaml",
    ".json",
    ".toml",
    ".ini",
    ".cfg",
    ".conf",
    ".xml",
    ".properties",
    ".txt",
    ".config",
    ".vars",
)
_ENV_VARIANT_RE = re.compile(r"^env\.(?:local|prod|production|dev|development|staging|stage|test|sandbox|live)(?:\.|$)")
CIM_ARB_ACK_KEYS = (
    "cim_arb_manual_move_ack",
    "cim_manual_move_ack",
    "arb_manual_move_ack",
    "manual_move_ack",
)


def is_secret_path_name(path: str) -> bool:
    """True for files that hold secrets: env files, keys, certs, credential and secrets configs.

    ``appsettings*.json`` is not refused here: it usually holds non-secret config the scan
    needs, so gather reads it and masks secret-named values instead.
    """
    name = path.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1].lower()
    if not name:
        return False
    if name in SECRET_PATH_NAMES:
        return True
    if name.endswith(SECRET_PATH_SUFFIXES):
        return True
    if name.startswith(SECRET_PATH_PREFIXES):
        return True
    if _ENV_VARIANT_RE.match(name):
        return True
    if "secret" in name:
        suffix = name[name.rfind("."):] if "." in name.lstrip(".") else ""
        if suffix in SECRET_CONFIG_SUFFIXES:
            return True
    return False


def cim_arb_ack_answered(answers: dict[str, Any]) -> bool:
    for key in CIM_ARB_ACK_KEYS:
        value = str(answers.get(key) or "").strip().lower()
        if value in YES_ANSWERS or value in {"acknowledged", "ack"}:
            return True
    return False


def companions_need_manual_move(companions: list[dict[str, Any]]) -> list[str]:
    needed: list[str] = []
    for item in companions or []:
        companion_id = str(item.get("id") or "")
        if companion_id in {"CIM", "ARB"} and companion_id not in needed:
            needed.append(companion_id)
    return needed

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

YES_ANSWERS = {"yes", "y", "true", "partner", "isv", "technology partner", "tech partner"}
NO_ANSWERS = {"no", "n", "false", "not a partner", "merchant"}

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

HTML_AMOUNT_PATTERNS = (
    r"""name\s*=\s*["']x_amount["'][^>]*value\s*=\s*["']([0-9]+(?:\.[0-9]+)?)["']""",
    r"""value\s*=\s*["']([0-9]+(?:\.[0-9]+)?)["'][^>]*name\s*=\s*["']x_amount["']""",
)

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

SECRET_ASSIGN = re.compile(
    r"(?i)\b((?:anet_)?(?:signature_key|transaction_key|tran_key|api_key|secret_key|secret|password|p12_password)|"
    r"vas_smb_(?:secret_key|p12_password))\b(\s*[:=]\s*)([\"']?)([^\s\"',;]+)(\3)"
)

SIM_QUESTIONS = (
    (
        "country",
        "The Authorize.Net app does not show country. Unified Checkout needs country. What two-letter country should the session use?",
        True,
    ),
    (
        "locale",
        "The Authorize.Net app does not show locale. Unified Checkout needs locale. What locale should the session use?",
        True,
    ),
    (
        "origin",
        "The Authorize.Net app does not show the browser https origin. Unified Checkout needs an https targetOrigins value that matches the page. What exact https origin should the session use?",
        True,
    ),
    (
        "receipt_url",
        "The form does not show a receipt URL. A Merchant Interface receipt setting may still exist and is not proven by this source. What https receipt URL should the replacement use?",
        True,
    ),
    (
        "cancel_url",
        "The form does not show a cancel URL. What https cancel URL should the replacement use?",
        True,
    ),
    (
        "checkout_layout",
        "Unified Checkout can use an embedded widget, a Pay button, or card fields. Which checkout layout should this replacement use? Ask and wait. Do not assume a layout.",
        True,
    ),
    (
        "add_payment_types",
        "This app already offers the payment method the code shows. Card-only stays card-only until the merchant adds types. Add wallets, eCheck, PayPal, or other listed types? Answer yes or no. Silence is not a no.",
        True,
    ),
    (
        "save_credentials",
        "The form does not offer saved cards. Should the checkout offer a saved payment method? Existing CIM profiles still need the official PCI-compliant data transfer warning. Answer yes or no.",
        True,
    ),
    (
        "payer_auth",
        "The form does not run Payer Authentication. Should this checkout run 3-D Secure? Answer yes or no. Do not enable it because Unified Checkout can.",
        True,
    ),
    (
        "fulfillment_needs_webhook",
        "Does fulfillment wait for the shopper to return, or does it need the webhook uc.orders.transactionresults? Answer wait or webhook. Do not add a webhook from silence.",
        True,
    ),
    (
        "send_receipt_email",
        "The Authorize.Net email receipt does not carry over. Should the merchant send its own receipt email? Answer yes or no.",
        True,
    ),
)


def _checkout_lead(product: str, facts: dict[str, Any]) -> str:
    """Name the detected checkout shape. DPM with card inputs is not a SIM form."""
    if product == "DPM" or (product == "SIM and DPM" and facts.get("card_inputs")):
        return "This DPM page collects card inputs on the merchant site."
    if product == "Accept.js":
        return "This Accept.js page collects card inputs and tokenizes them."
    if product == "Accept Hosted":
        return "This Accept Hosted checkout uses a hosted payment page."
    if product in {"SIM", "SIM and DPM"}:
        return "This SIM hosted form has no card inputs on the merchant page."
    if facts.get("card_inputs"):
        return "This page collects card inputs on the merchant site."
    return "This checkout source does not show the missing field."


def _shape_question(product: str, qid: str, text: str, facts: dict[str, Any]) -> str:
    """Rewrite SIM-default question copy so it matches the detected product."""
    lead = _checkout_lead(product, facts)
    rewrites = {
        "receipt_url": (
            f"{lead} The source does not show a receipt URL. "
            "A Merchant Interface receipt setting may still exist and is not proven by this source. "
            "What https receipt URL should the replacement use?"
            if product == "SIM"
            else f"{lead} The source does not show a receipt URL. What https receipt URL should the replacement use?"
        ),
        "cancel_url": f"{lead} The source does not show a cancel URL. What https cancel URL should the replacement use?",
        "save_credentials": (
            f"{lead} The source does not offer saved cards. Should the checkout offer a saved payment method? "
            "Existing CIM profiles still need the official PCI-compliant data transfer warning. Answer yes or no."
        ),
        "payer_auth": (
            f"{lead} The source does not run Payer Authentication. Should this checkout run 3-D Secure? "
            "Answer yes or no. Do not enable it because Unified Checkout can."
        ),
        "checkout_layout": (
            f"{lead} Unified Checkout can use an embedded widget, a Pay button, or card fields. "
            "Which checkout layout should this replacement use? Ask and wait. Do not assume a layout."
        ),
        "country": f"{lead} The source does not show country. Unified Checkout needs country. What two-letter country should the session use?",
        "locale": f"{lead} The source does not show locale. Unified Checkout needs locale. What locale should the session use?",
        "origin": (
            f"{lead} The source does not show the browser https origin. Unified Checkout needs an https "
            "targetOrigins value that matches the page. What exact https origin should the session use?"
        ),
        "add_payment_types": (
            f"{lead} This app already offers the payment method the code shows. Unified Checkout can also "
            "offer wallets, eCheck, PayPal, and other listed types. Add any of those? Answer yes or no. Silence is not a no."
        ),
    }
    return rewrites.get(qid, text)


def http_signature_refusal() -> str:
    return (
        "# Authentication\n\n"
        "This guide uses JWT only. "
        "Ask which JWT form to use.\n\n"
        "JWT forms: P12 certificate, shared secret key pair, and REST Client SDK. "
        "No one form is assumed. `shared_secret` is a JWT form.\n\n"
        + "\n".join(http_signature_answer_lines())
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


def is_http_signature(value: str) -> bool:
    return value.strip().lower() in HTTP_SIGNATURE_KEYS


class InventoryToolHandler:
    def get_guidance_identity(self) -> str:
        catalog = load_api_catalog()
        docs = catalog.get("docs") or {}
        stamp = catalog.get("source_stamp") or {}
        authorize_net = str(stamp.get("authorize_net") or docs.get("authorize_net") or "https://developer.authorize.net")
        vas = str(stamp.get("vas") or docs.get("vas") or "https://docs.visaacceptance.com/vas/experience/")
        vas_smb = str(stamp.get("vas_smb") or docs.get("vas_smb") or "https://docs.visaacceptance.com/smb/experience/")
        confirmed_on = str(stamp.get("confirmed_on") or "")
        auth = AUTH_PARAGRAPH
        refusal = start_refusal(auth)
        if refusal:
            return refusal
        required = ", ".join(f"`{name}`" for name in GATHER_TO_CHECK_TOOLS if name != "get_guidance_identity")
        lines = [
            "# Guidance identity",
            "",
            f"- Package version: `{__version__}`",
            "- Version alone is not enough. Quote the auth paragraph below.",
            f"- Auth paragraph: {auth}",
            "- Call the environments Production and Sandbox. Do not lead with CAS.",
            f"- Required tools: {required}. "
            "`gather_anet_excerpts` may accept a local path or public GitHub URL "
            "and then feeds the same excerpt inventory path.",
            f"- Source stamp: official hubs confirmed on `{confirmed_on}`.",
            f"- Authorize.Net hub: {authorize_net}",
            f"- VAS hub: {vas}",
            f"- VAS SMB hub: {vas_smb}",
            "- Compass stays a naming aid. Official hubs are the identity source for Authorize.Net and VAS methods.",
            "- If the quoted auth paragraph is not JWT only, "
            "or it uses the retired sandbox deadline wording, stop and reload `anet-vas-smb-mcp`. Do not continue into a replacement.",
            "- Leave one `anet-vas-smb-mcp` server connected. A stale user-level server can answer while this checkout is current.",
            "- Refuse to start a migration when gather-to-check tools are missing or the auth paragraph is stale.",
            "- Network: only `verify_sandbox_credentials` calls VAS, and only the Sandbox host after `confirm=\"yes\"` "
            "with one read-only GET. This MCP never sends a payment and never calls Production.",
        ]
        lines.extend(identity_gate_lines(auth))
        lines.append("- Next tool: `gather_anet_excerpts` or `inventory_anet_integration`.")
        return "\n".join(lines)

    def inventory_anet_integration(self, files: str, hint: str = "", answers: str = "") -> str:
        refusal = start_refusal()
        if refusal:
            return refusal
        parsed = _parse_files(files)
        if isinstance(parsed, str):
            return parsed
        refused = [item for item in parsed if item.get("refused")]
        usable = [item for item in parsed if not item.get("refused")]
        if refused and not usable:
            return maybe_append(
                "# Inventory refused\n\n"
                "The MCP does not read secret files. Pass source excerpts. "
                "Do not pass `.dev.vars`, `.env`, or `.p12` paths.\n\n"
                + "\n".join(f"- {quote_untrusted(item.get('path'))}" for item in refused),
                "inventory",
                summary_fields("unidentified", {}, [], [], [str(item.get("path")) for item in refused]),
            )
        facts = _collect_facts(usable)
        _mark_plugin_method(facts)
        mixed = mixed_tree_products(facts)
        if mixed:
            return maybe_append(
                mixed_tree_reply(mixed),
                "inventory",
                summary_fields("unidentified", facts, [], [], []),
            )
        product, evidence, missing = _detect_product(facts, hint)
        companions = _detect_companions(facts, hint)
        facts["companions"] = companions
        answer_map = _parse_answers(answers) if answers.strip() else {}
        if isinstance(answer_map, str):
            return answer_map
        code_product = product
        facts["code_product"] = code_product
        claimed_conflict = claim_conflict(code_product, answer_map)
        if claimed_conflict:
            return claim_conflict_reply(code_product, claimed_conflict)
        walk, product_source = effective_product(code_product, answer_map)
        if product_source == "claim":
            evidence = list(evidence) + [
                f"User claim names `{walk}`. This is a user claim, not a code signal."
            ]
        dest_product = walk if product_source == "claim" else code_product
        conflict = (
            destination_conflict(dest_product, facts, answer_map)
            if dest_product not in {"unidentified", ""}
            else []
        )
        if conflict:
            return conflict_reply(dest_product, conflict, facts, answer_map)
        questions = _open_questions(dest_product, facts, answer_map)
        product = dest_product if dest_product not in {"unidentified", ""} else code_product
        lines = [
            "# Authorize.Net inventory",
            "",
            UNTRUSTED_SCAN_BANNER,
            "",
            "The client passed excerpts. This tool did not open a folder and did not call the network.",
            "Demo material stays outside the catalog. Excerpts may come from a demo folder the user supplies. "
            "The catalog holds products and methods. It does not absorb demo setup, demo secrets, or demo sample values. "
            "No folder named ANET Demos is assumed.",
            "",
            f"- Detected product: {quote_untrusted(product)}",
        ]
        lines.extend(destination_lines(dest_product, facts, answer_map))
        lines.extend(claim_lines(code_product, answer_map))
        lines.append("")
        if hint.strip():
            lines.append(f"- Client hint: {quote_untrusted(hint)}")
        if refused:
            lines.append("- Refused secret paths: " + ", ".join(quote_untrusted(item.get("path")) for item in refused))
        if facts.get("truncated"):
            lines.append("- One or more excerpts were truncated.")
        if facts.get("redacted"):
            lines.append("- Secret-looking values were redacted and are not printed.")
        lines.extend(["", "## Evidence", ""])
        for line in evidence:
            lines.append(f"- {line}")
        if missing:
            lines.extend(["", "## Missing signals", ""])
            for line in missing:
                lines.append(f"- {line}")
        lines.extend(["", "## Checkout facts", ""])
        if facts.get("amount"):
            lines.append(f"- amount: {quote_untrusted(facts.get('amount'))}")
        elif facts.get("amount_mode") == "dynamic":
            from anet_vas_smb_mcp.utils.scan import format_locations

            where = format_locations(list(facts.get("amount_locations") or []), limit=2)
            lines.append(f"- amount: dynamic, computed by the code{(' at ' + where) if where else ''}")
        else:
            lines.append("- amount: (not shown)")
        for key in (
            "currency",
            "currency_source",
            "country",
            "country_source",
            "x_type",
            "x_method",
            "relay",
            "language",
            "environment",
            "jwt_form",
        ):
            value = facts.get(key)
            lines.append(f"- {key}: {quote_untrusted(value) if value else '(not shown)'}")
        lines.append(f"- billing/AVS: {'shown' if facts.get('billing_shown') else '(not shown)'}")
        lines.append(
            f"- email: {quote_untrusted(facts.get('email')) if facts.get('email') else ('shown' if facts.get('email_shown') else '(not shown)')}"
        )
        lines.append(f"- CVV: {'shown' if facts.get('cvv_shown') else '(not shown)'}")
        lines.append(f"- card inputs: {'shown' if facts.get('card_inputs') else '(not shown)'}")
        lines.append(f"- locale: {quote_untrusted(facts.get('locale')) if facts.get('locale') else '(not shown)'}")
        lines.append(f"- origin: {quote_untrusted(facts.get('origin')) if facts.get('origin') else '(not shown)'}")
        lines.append(
            f"- receipt/return URL: {quote_untrusted(facts.get('receipt_url')) if facts.get('receipt_url') else '(not shown)'}"
        )
        lines.append(f"- cancel URL: {quote_untrusted(facts.get('cancel_url')) if facts.get('cancel_url') else '(not shown)'}")
        if facts.get("browser_language"):
            lines.append(f"- browser language: {facts.get('browser_language')} (server language above)")
        routes = facts.get("server_routes") or []
        if routes:
            from anet_vas_smb_mcp.utils.scan import format_locations

            lines.append(f"- server routes: {format_locations(routes, limit=6)}")
        lines.append("")
        lines.append("Present fields: " + (", ".join(facts.get("fields_present") or []) or "(none)"))
        lines.append("Absent from the form: " + (", ".join(facts.get("fields_absent") or []) or "(none listed)"))
        if product in {"SIM", "SIM and DPM"}:
            lines.append(
                "Receipt, cancel, and email-receipt settings absent from the form may still exist "
                "in the Merchant Interface. This source cannot prove they are off."
            )
        if not facts.get("scan_complete"):
            lines.append(
                "Scan incomplete: excerpts do not include the page, the server route, and the payment fields. "
                "An earlier notes file is not a source."
            )
        lines.extend(["", "## Secret store", ""])
        stores = facts.get("secret_stores") or []
        if stores:
            lines.append("- Inventory showed: " + ", ".join(quote_untrusted(name) for name in stores))
            lines.append("- Place `VAS_SMB_*` names in that store. Do not write a new secret-file layout.")
        else:
            lines.append("- (not shown)")
            lines.append(
                "- Ask where this merchant stores secrets. Do not write a new secret-file layout. "
                "Do not copy `.env.example` to `.env` unless that is the store the inventory showed."
            )
        lines.extend(["", "## Partner integration", ""])
        if facts.get("partner_shown"):
            lines.append("- The excerpts show a partner or technology-partner integration.")
            lines.append("- `clientReferenceInformation.partner.solutionId` stays a placeholder until the code or the user supplies the value.")
        else:
            lines.append("- The excerpts do not show a partner or technology-partner integration.")
            lines.append(
                "- Ask whether this is a partner integration before requiring "
                "`clientReferenceInformation.partner.solutionId`. OAuth stays out."
            )
        lines.extend(["", "## Multi-tenant", ""])
        if facts.get("multi_tenant"):
            from anet_vas_smb_mcp.utils.scan import format_locations

            lines.append("- multi_tenant: yes. Authorize.Net credentials are held per tenant (merchant, account, or shop).")
            lines.append(f"- Signals: {format_locations(list(facts.get('multi_tenant_locations') or []))}")
            lines.append(
                "- Each tenant moves on its own with its own VAS SMB JWT credentials (`partner_onboarding` workstream). "
                "Amount, currency, and country are per transaction."
            )
        else:
            lines.append("- multi_tenant: no per-tenant Authorize.Net credentials shown.")
        if facts.get("anet_solution_id_locations"):
            from anet_vas_smb_mcp.utils.multitenant import SOLUTION_ID_NOTE

            lines.append(f"- {SOLUTION_ID_NOTE}")
        lines.extend(["", "## Logging", "", f"- {LOGGING_RULE}"])
        lines.extend(["", "## Detected companions", ""])
        lines.extend(_companion_lines(companions, product, hint))
        lines.extend(["", "## Hosts found", ""])
        hosts = facts.get("hosts") or []
        if hosts:
            for host in hosts:
                lines.append(f"- {quote_untrusted(host)}")
        else:
            lines.append("- (none shown)")
        from anet_vas_smb_mcp.tools.move_tools import (
            move_sections,  # local import: move_tools imports this module
        )

        lines.extend(move_sections(facts, dest_product, companions))
        lines.extend(["", "## Open questions", ""])
        if questions:
            lines.extend(grouped_question_lines(questions))
        else:
            lines.append("- No open merchant questions from this inventory.")
        mapped = _map_concept(dest_product if dest_product not in {"unidentified", ""} else "")
        dest_now = destination_id(dest_product, facts, answers=answer_map)
        next_calls = [
            "",
            "## Next calls",
            "",
            "- `get_guidance_identity`",
        ]
        if mapped:
            next_calls.append(f"- `map_anet_concept` with `{mapped}` and the same excerpts")
            next_calls.append(f"- `get_field_map` with `{mapped}` and the same excerpts")
        else:
            next_calls.append(
                "- Product is not identified. Do not next-call a hosted mapping from an unnamed product."
            )
            if any(str(item.get("id") or "").startswith("q_") for item in questions):
                next_calls.append("- Ask the questionnaire. Wait. Those answers are user claims, not code signals.")
            elif not dest_now:
                next_calls.append(
                    "- Gather found no Authorize.Net code signal. Ask whether the user still wants a move assessment "
                    "before asking the questionnaire."
                )
        next_calls.extend(
            [
                *_companion_next_calls(companions),
            ]
        )
        if dest_now:
            next_calls.append("- `get_catalog_endpoint` for the destination path this inventory named")
        else:
            next_calls.append("- Do not look up a Unified Checkout, Flex, Pay by Link, or Payments catalog path while destination is none.")
        next_calls.extend(
            [
                "- Ask the open questions. Do not fill them with a sample, a usual option, or silence.",
                "- `draft_move_plan` with the same excerpts and the user answers",
            ]
        )
        lines.extend(next_calls)
        return maybe_append(
            "\n".join(lines),
            "inventory",
            summary_fields(
                product,
                facts,
                companions,
                questions,
                [str(item.get("path")) for item in refused],
                answers=answer_map,
            ),
        )

    def draft_migration_plan(
        self,
        files: str = "",
        environment: str = "",
        jwt_form: str = "",
        language: str = "",
        path_mode: str = "modify_existing",
        answers: str = "",
        destination: str = "",
    ) -> str:
        refusal = start_refusal()
        if refusal:
            return refusal
        if is_http_signature(jwt_form) or is_http_signature(destination):
            return http_signature_refusal()
        answer_map = _parse_answers(answers)
        if isinstance(answer_map, str):
            return answer_map
        if jwt_form.strip():
            answer_map.setdefault("jwt_form", jwt_form.strip())
        if environment.strip():
            answer_map.setdefault("environment", environment.strip())
        if language.strip():
            answer_map.setdefault("language", language.strip())
        if destination.strip() and files.strip():
            answer_map.setdefault("destination", destination.strip())
        chosen_form = str(answer_map.get("jwt_form") or "")
        if chosen_form and is_http_signature(chosen_form):
            return http_signature_refusal()
        if chosen_form and chosen_form.strip().lower() not in JWT_FORMS and chosen_form.strip().lower() not in {
            "jwt",
            "overview",
        }:
            return errors.unknown_topic(chosen_form, ["p12", "shared_secret", "rest_sdk"])
        if chosen_form.strip().lower() in {"jwt", "overview"}:
            answer_map.pop("jwt_form", None)

        facts: dict[str, Any] = {"code_product": "unidentified"}
        product = "unidentified"
        evidence: list[str] = []
        walk = product
        product_source = "unidentified"
        if files.strip():
            parsed = _parse_files(files)
            if isinstance(parsed, str):
                return parsed
            usable = [item for item in parsed if not item.get("refused")]
            if not usable:
                return self.inventory_anet_integration(files)
            facts = _collect_facts(usable)
            _mark_plugin_method(facts)
            mixed = mixed_tree_products(facts)
            if mixed:
                return mixed_tree_reply(mixed)
            product, evidence, _missing = _detect_product(facts, "")
            facts["companions"] = _detect_companions(facts, "")
            facts["code_product"] = product
            claimed_conflict = claim_conflict(product, answer_map)
            if claimed_conflict:
                return claim_conflict_reply(product, claimed_conflict)
            walk, product_source = effective_product(product, answer_map)
            if product_source == "claim":
                evidence = list(evidence) + [
                    f"User claim names `{walk}`. This is a user claim, not a code signal."
                ]
        else:
            facts["companions"] = []
            walk, product_source = effective_product(product, answer_map)
            if product_source == "claim":
                evidence = [f"User claim names `{walk}`. This is a user claim, not a code signal."]
        dest_product = walk if product_source == "claim" else product
        shown_form = str(facts.get("jwt_form") or "").strip().lower()
        if shown_form and "jwt_form" not in answer_map:
            answer_map["jwt_form"] = shown_form
        conflict = (
            destination_conflict(dest_product, facts, answer_map)
            if files.strip() and dest_product not in {"unidentified", ""}
            else []
        )
        if conflict:
            return conflict_reply(dest_product, conflict, facts, answer_map)
        questions = _open_questions(dest_product, facts, answer_map)
        locked = _locked_destination(dest_product, facts, answer_map)
        confirmed = _plan_destination(answer_map.get("destination"), locked, dest_product, facts, answer_map)
        env_label, host = _environment(answer_map.get("environment") or facts.get("environment"))
        form_key = str(answer_map.get("jwt_form") or "").strip().lower()
        form_label = JWT_FORMS.get(form_key, "")
        origin = str(answer_map.get("origin") or "")
        origin_blocks_ready = False
        if origin:
            origin_status, _origin_stored = normalize_origin(origin)
            origin_blocks_ready = origin_status == "invalid" or bool(_origin_error(origin))
        ready = ready_bit(dest_product, facts, answer_map, questions) and not origin_blocks_ready
        lines = [
            "# Move build plan",
            "",
            f"- Identified product: `{dest_product}`",
            f"- Path mode: `{path_mode or 'modify_existing'}`",
            f"- Replacement ready: `{'yes' if ready and confirmed else 'no'}`",
            "- Guidance only. This MCP does not send a payment.",
            "- There is no dual run.",
            "- Authentication is JWT only.",
            "",
            "## Evidence",
            "",
        ]
        if evidence:
            for line in evidence:
                lines.append(f"- {line}")
        elif facts.get("paths"):
            lines.append("- Excerpts were passed. The payment product is not identified from those excerpts.")
            for path in list(facts.get("paths") or [])[:8]:
                lines.append(f"- `{path}`")
        else:
            lines.append("- No excerpts were passed. Inventory the source first.")
        companions = facts.get("companions") or []
        lines.extend(["", "## Detected companions", ""])
        lines.extend(_companion_lines(companions, product, ""))
        lines.extend(["", "## Destination", ""])
        lines.extend(destination_lines(dest_product, facts, answer_map))
        lines.extend(claim_lines(product, answer_map))
        lines.append(f"- Locked fit from the current rule: {locked}")
        if confirmed:
            lines.append(f"- Destination used: {confirmed}")
        else:
            lines.append("- Destination used: unidentified. Do not invent a destination.")
        if destination_id(dest_product, facts, answers=answer_map) == "unified_checkout":
            lines.append("- Flex is not the choice while Unified Checkout can do the job shown in the code.")
        elif destination_id(dest_product, facts, answers=answer_map) == "flex":
            lines.append("- Flex is used only because Unified Checkout cannot do the job shown in the code.")
        workstreams = detect_workstreams(dest_product, facts, companions, answer_map) if facts else []
        ws_ids = [row["id"] for row in workstreams]
        lines.extend(["", "## Carried from the code", ""])
        lines.extend(_carried_lines(facts, answer_map))
        lines.extend(["", "## Answers in this plan", ""])
        answer_state = normalize_answer_set(answer_map)
        stored = answer_state["stored"]
        if answer_map:
            for key in sorted(answer_map):
                if key in answer_state["invalid"]:
                    lines.append(f"- {key}: unnormalized `{answer_map[key]}`")
                    continue
                value = stored.get(key, answer_map[key])
                if key == "environment":
                    label, _host = _environment(value)
                    if label:
                        value = label
                lines.append(f"- {key}: {value}")
        else:
            lines.append("- No user answers yet.")
        lines.extend(ready_lines(answer_map, facts))
        lines.extend(["", "## Session and auth", ""])
        if "plugin_swap" in ws_ids:
            lines.append(
                "- Plugin swap: the replacement plugin creates sessions and signs requests. The lines below apply only "
                "to custom code beside the platform."
            )
        if env_label and host:
            lines.append(f"- Environment: {env_label}")
            lines.append(f"- VAS host: `{host}`")
        else:
            lines.append("- Environment: unanswered. Do not assume Sandbox.")
        dest = destination_id(dest_product, facts, answers=answer_map)
        if dest == "unified_checkout":
            lines.append("- Session call: `POST /uc/v1/sessions` when the locked destination is Unified Checkout.")
            lines.append(
                "- Required session fields: allowedPaymentTypes, country, locale, "
                "amount, currency, and https targetOrigins. Omit clientVersion by default. "
                "An optional pin is MAJOR or MAJOR.MINOR only."
            )
        elif dest == "rest_api":
            lines.append("- Payment call: `POST /pts/v2/payments`. Destination id `rest_api`.")
        elif dest == "pay_by_link":
            lines.append("- Destination id `pay_by_link`. Pay by Link. Do not ask the merchant to confirm this locked fit.")
        elif dest == "flex":
            lines.append("- Flex is used only because Unified Checkout cannot do the job shown in the code.")
            lines.append("- Session call: `POST /microform/v2/sessions`.")
        elif dest == "webhooks":
            lines.append("- Destination id `webhooks`.")
        elif dest == "tms":
            lines.append("- Destination id `tms`. TMS REST manage. No checkout session and no payment call.")
        elif dest == "reporting":
            lines.append("- Destination id `reporting`. Reporting REST. Payments REST is not the destination.")
            lines.append("- Map each shown reporting method to the related VAS reporting REST call.")
        else:
            lines.append("- Destination is unidentified. Do not invent a Unified Checkout session.")
        lines.extend(jwt_teaching_lines())
        if dest == "tms":
            lines.append("- Sign the TMS request with JWT.")
        elif dest == "reporting":
            lines.append("- Sign the reporting request with JWT.")
        elif dest == "rest_api":
            lines.append("- Sign the payment request with JWT.")
        else:
            lines.append("- Sign the session request with JWT.")
        if dest == "flex":
            lines.append("- Browser loads Flex Microform fields from the session.")
            lines.append("- Session response field source: Flex Microform Get Started page.")
        elif dest == "unified_checkout":
            lines.append("- Browser loads clientLibrary and clientLibraryIntegrity from the session.")
            lines.append("- Session response field source: Unified Checkout Get Started page.")
        if form_label:
            lines.append(f"- JWT form: {form_label}")
            if form_key in {"rest_sdk", "sdk", "rest client sdk"}:
                lines.append("- REST Client SDK setup: call `get_auth_guidance` with mode=`rest_sdk`.")
                lines.append("- This plan does not fill SDK config from a sample.")
                lines.append(
                    "- Official SDK index: https://developer.visaacceptance.com/resources/rest-api-sdks.html"
                )
                lines.append(
                    "- SDK setup tutorial: https://docs.visaacceptance.com/experience/merchant/get-started/rest-sdk/sdk-integration/"
                )
                lines.append(
                    "- Install intro: https://developer.visaacceptance.com/docs/vas/en-us/platform/developer/all/rest/rest-getting-started/restgs-sdk-intro/restgs-sdk-install-intro.html"
                )
                lines.append(
                    "- Do not download SDKs from this MCP. Point the merchant tree at the official language SDK after language is answered."
                )
        else:
            lines.append("- JWT form: unanswered. Do not choose P12, shared secret, or REST Client SDK.")
            lines.append("- Coding tools must ask and wait for `jwt_form` before a coding sketch.")
        lines.append("- MLE shapes: encryptedRequest and encryptedResponse. RSA is RSA-OAEP-256. Do not copy crypto samples.")
        if origin:
            origin_status, origin_stored = normalize_origin(origin)
            origin_error = _origin_error(origin)
            if origin_status == "invalid" or origin_error:
                lines.append(
                    f"- Origin check: {origin_error or 'Stop. A package-registry or other non-page host is not a Unified Checkout origin.'}"
                )
            else:
                lines.append(f"- Origin: `{origin_stored or origin}`")
        lines.extend(workstream_sections(workstreams, questions, facts, dest=dest))
        lines.extend(multi_tenant_plan_lines(facts))
        lines.extend(["", "## Files", ""])
        if "plugin_swap" in ws_ids:
            # The replacement plugin carries checkout, saved cards, 3DS, and wallets; only custom code changes.
            code_change = any(ws in {"checkout", "server_charge", "webhooks", "reporting", "partner_onboarding"} for ws in ws_ids)
            code_change = code_change or any(plugin_reads_gateway_name(row) for row in workstreams)
        else:
            code_change = any(ws not in {"virtual_terminal", "anet_refund_only"} for ws in ws_ids) or not ws_ids
        if "plugin_swap" in ws_ids and not code_change:
            lines.append("- Plugin swap: no code files change. Configure the replacement plugin; keep the old plugin for refunds only.")
        elif confirmed and "unified checkout" in confirmed.lower():
            lines.append("- Add a server route that creates the Unified Checkout session.")
            lines.append("- Change the page so it stops the Authorize.Net form post and mounts Unified Checkout.")
            lines.append("- Add a return route, a receipt route, and a cancel route. Confirm the payment on the server.")
            lines.append("- Coding start: `uc_session`, then `uc_browser`. Do not start from `basic_payment`.")
        elif confirmed and "flex" in confirmed.lower() and "unified checkout" not in confirmed.lower():
            lines.append("- Unified Checkout cannot do the job shown in the code. Use the Flex fallback named in the lock.")
        elif not ws_ids:
            lines.append("- File list waits for a locked destination and the other answers.")
        scanned = files_lines(workstreams, facts)
        if scanned:
            lines.append("- Scanned files to change, by workstream (path and line of each signal):")
            lines.extend("  " + line for line in scanned)
        elif ws_ids:
            lines.append("- The excerpts show no line-level signal to change.")
        lines.extend(["", "## Sandbox checks", ""])
        lines.append("- Each workstream above lists its own Sandbox checks.")
        dest_now = destination_id(dest_product, facts, answers=answer_map)
        if dest_now == "tms":
            lines.append("- TMS customer and customer-scoped payment instrument manage calls succeed on Sandbox.")
            lines.append("- No charge is required. Do not add a payment unless a payment product is also shown.")
        else:
            if "checkout" in ws_ids or is_hosted_uc_product(product):
                lines.append("- Session created. Checkout mounted.")
            lines.append("- Approval and decline judged with the response-code guide. Decline status is DECLINED.")
            lines.append("- Keep session failure, cancel, DECLINED, INVALID_REQUEST, and held review separate.")
        lines.append(f"- Results visible at `{PortalUrls.SANDBOX}` for Sandbox.")
        if str(answer_map.get("fulfillment_needs_webhook") or "").lower() in {"webhook", "yes"}:
            lines.append("- Webhook product id `unifiedCheckout` and event `uc.orders.transactionresults`.")
        lines.extend(["", "## Open questions", ""])
        if questions:
            start, later = question_groups(questions)
            lines.extend(["### Needed to start", ""])
            for question in start or []:
                kind = "required" if question.get("required") else "optional"
                lines.append(f"- `{question['id']}` ({kind}): {question['question']}")
            if not start:
                lines.append("- None. The Sandbox build can start.")
            lines.extend(["", "### Needed before go-live", ""])
            for question in later:
                kind = "required" if question.get("required") else "optional"
                lines.append(f"- `{question['id']}` ({kind}): {question['question']}")
            if not later:
                lines.append("- None.")
            lines.append("")
            lines.append("The replacement is not complete while an open question that changes the build is unanswered.")
        else:
            lines.append("- No open questions.")
        lines.extend(["", "## Out of scope", ""])
        if companions_need_manual_move(companions):
            lines.append(
                f"- Moving stored CIM profiles or ARB subscriptions by code. They need the {DATA_TRANSFER}; "
                "the code and system changes for TMS and Subscriptions are in scope."
            )
        lines.append("- Production keys")
        lines.append("- Any payment sent by this MCP")
        plan_fields = summary_fields(product, facts, companions, questions, answers=answer_map)
        dest_now = destination_id(dest_product, facts, answers=answer_map)
        if dest_now:
            plan_fields["destination_id"] = dest_now
        plan_fields["workstreams"] = ws_ids
        plan_fields["replacement_ready"] = bool(ready and confirmed)
        if ready and confirmed:
            lines.append("- Next tool: `get_code_template`.")
            plan_fields["next_tool"] = "get_code_template"
        else:
            lines.append("- Next tool: answer the open questions, then call `draft_move_plan` again.")
            plan_fields["next_tool"] = "draft_move_plan"
        return maybe_append("\n".join(lines), "plan", plan_fields)

    def check_replacement(
        self,
        files: str,
        answers: str = "",
        product: str = "",
        source_files: str = "",
        destination: str = "",
    ) -> str:
        parsed = _parse_files(files)
        if isinstance(parsed, str):
            return parsed
        answer_map = _parse_answers(answers)
        if isinstance(answer_map, str):
            return answer_map
        if is_http_signature(destination) or is_http_signature(str(answer_map.get("destination") or "")):
            return http_signature_refusal()
        if is_http_signature(str(answer_map.get("jwt_form") or "")):
            return http_signature_refusal()
        if destination.strip():
            answer_map.setdefault("destination", destination.strip())
        if product.strip():
            answer_map.setdefault("product", product.strip())

        source_facts: dict[str, Any] = {}
        companions: list[dict[str, Any]] = []
        inventoried = ""
        missing_source = not source_files.strip()
        detected = ""
        if source_files.strip():
            source_parsed = _parse_files(source_files)
            if isinstance(source_parsed, str):
                return source_parsed
            source_usable = [item for item in source_parsed if not item.get("refused")]
            if source_usable:
                source_facts = _collect_facts(source_usable)
                mixed = mixed_tree_products(source_facts)
                if mixed:
                    return mixed_tree_reply(mixed)
                detected, _evidence, _missing = _detect_product(source_facts, "")
                companions = _detect_companions(source_facts, "")
                source_facts["companions"] = companions
                source_facts["code_product"] = detected
                claimed_conflict = claim_conflict(detected, answer_map)
                if claimed_conflict:
                    return claim_conflict_reply(detected, claimed_conflict)
                argued = _normalize_product(product)
                if argued and detected in {
                    "SIM",
                    "DPM",
                    "SIM and DPM",
                    "Accept Hosted",
                    "Accept.js",
                    "AIM",
                    "ANET API",
                    "Simple Checkout",
                    "Invoicing",
                    "Silent Post",
                    "Relay Response",
                } and argued != detected and not (detected == "SIM and DPM" and argued in {"SIM", "DPM"}):
                    return claim_conflict_reply(detected, argued)
                walk, product_source = effective_product(detected, answer_map)
                if product_source == "claim":
                    inventoried = walk
                else:
                    inventoried = _normalize_product(detected) or inventoried

        usable = [item for item in parsed if not item.get("refused")]
        blob = "\n".join(str(item.get("excerpt") or "") for item in usable)
        lowered = blob.lower()
        conflict = destination_conflict(inventoried, source_facts, answer_map) if inventoried else []
        if conflict:
            return conflict_reply(inventoried, conflict, source_facts, answer_map)
        locked = _locked_destination(inventoried, source_facts, answer_map) if inventoried else "Unidentified. Do not invent a destination."
        resolved = _plan_destination(answer_map.get("destination"), locked, inventoried, source_facts, answer_map)
        kind = _destination_kind(resolved, inventoried)
        source_blob = str(source_facts.get("blob") or "")
        flags: list[str] = []
        from anet_vas_smb_mcp.utils.questionnaire import saved_cards_claimed

        manual_move = companions_need_manual_move(companions)
        if saved_cards_claimed(answer_map) and not manual_move:
            manual_move = ["claimed saved cards or subscriptions"]
        if inventoried == "Accept Customer" and "CIM" not in (manual_move or []):
            manual_move = list(manual_move or []) + ["CIM"]
        ack_ok = cim_arb_ack_answered(answer_map)

        if _leftover_http_signature(usable):
            flags.append("Leftover request-signature headers are present. Sign the request with JWT.")
        if "x_fp_sequence" in lowered or "x_fp_timestamp" in lowered:
            flags.append("Authorize.Net SIM fingerprint fields are still present.")
        if re.search(r"v-c-merchant-id\s*[:=]", lowered) and "authorization" not in lowered:
            flags.append("v-c-merchant-id appears as a header. The merchant id is a JWT claim.")
        if _has_form_post(lowered):
            flags.append("Authorize.Net form post or SIM fingerprint is still present.")
        if _has_silent_post(lowered):
            flags.append("Authorize.Net Silent Post is still present.")
        legacy_refund_note = ""
        if _has_vas_path(lowered) and _has_anet_payment_path(lowered):
            if _is_legacy_refund_only(lowered) and _legacy_refund_answered(answer_map):
                legacy_refund_note = (
                    "Authorize.Net refund/void-only path kept for payments taken before cutover "
                    "(`anet_legacy_refund_path` answered). Retire it when the refund window for the "
                    "last Authorize.Net payment closes. This is not a dual run."
                )
            else:
                flags.append(
                    "Remaining Authorize.Net payment path is still beside the VAS path. "
                    "If it only refunds or voids payments taken on Authorize.Net before cutover, "
                    "answer `anet_legacy_refund_path` yes and keep only refundTransaction/voidTransaction there."
                )

        if kind == "uc":
            if "allowedpaymenttypes" not in lowered:
                flags.append("Session field missing: allowedpaymenttypes.")
            version_status, _version = normalize_client_version(
                answer_map.get("client_version") or answer_map.get("clientVersion") or ""
            )
            if version_status == "invalid":
                flags.append(
                    "clientVersion pin must be MAJOR or MAJOR.MINOR. Free-text such as exclude is not a pin. "
                    "Omit is the default."
                )
            if "clientversion" in lowered:
                pin = re.search(r"clientversion[\"']?\s*[:=]\s*[\"']?([^\s,\"']+)", blob, re.I)
                if pin and normalize_client_version(pin.group(1))[0] == "invalid":
                    flags.append(
                        "Replacement clientVersion is not a MAJOR or MAJOR.MINOR pin. Omit the field or pin a version."
                    )
            if "https://" not in lowered:
                flags.append("Session field missing: https://.")
            if "targetorigins" in lowered and "https://" not in lowered:
                flags.append("targetOrigins does not show an https origin.")
            flags.extend(origin_flags(blob, answer_map))
            flags.extend(jwt_claim_flags(blob))
            flags.extend(mle_lock_flags(blob))
            if "encryptedrequest" not in lowered or "encryptedresponse" not in lowered:
                flags.append("MLE shapes missing on the session POST.")
            if "rsa-oaep-256" not in lowered:
                flags.append("RSA-OAEP-256 is not named.")
            receipt = str(answer_map.get("receipt_url") or "")
            cancel = str(answer_map.get("cancel_url") or "")
            if receipt:
                receipt_status, _receipt_stored = normalize_page_url(receipt)
                if receipt_status != "ok":
                    flags.append(
                        "Receipt URL is not ready. Use an https URL with a hostname. "
                        "An http URL does not pass this check."
                    )
                elif receipt not in blob:
                    flags.append("Receipt route missing after the receipt URL was answered.")
            if cancel:
                cancel_status, _cancel_stored = normalize_page_url(cancel)
                if cancel_status != "ok":
                    flags.append(
                        "Cancel URL is not ready. Use an https URL with a hostname. "
                        "An http URL does not pass this check."
                    )
                elif cancel not in blob:
                    flags.append("Cancel route missing after the cancel URL was answered.")
            types_answer = (
                answer_map.get("allowedPaymentTypes")
                or answer_map.get("allowed_payment_types")
                or answer_map.get("payment_types")
                or ""
            )
            if types_answer:
                types_status, _types_stored = normalize_payment_types(types_answer)
                if types_status != "ok":
                    flags.append(
                        "allowedPaymentTypes is not ready. Use a listed payment type such as PANENTRY. "
                        "An unknown type such as VISA does not pass this check."
                    )
            types_in_blob = re.search(
                r"allowedpaymenttypes[\"']?\s*[:=]\s*(\[[^\]]*\]|[\"'][^\"']+[\"']|[A-Za-z0-9_,\s]+)",
                blob,
                re.I,
            )
            if types_in_blob:
                raw_types = types_in_blob.group(1).strip("[]\"' ")
                if raw_types and not raw_types.startswith("<"):
                    blob_status, _blob_stored = normalize_payment_types(raw_types.replace('"', "").replace("'", ""))
                    if blob_status == "invalid":
                        flags.append(
                            "Replacement allowedPaymentTypes uses an unknown payment type. "
                            "Use a listed type such as PANENTRY."
                        )
            if _inventory_sale_type(source_facts, answer_map) and not _replacement_keeps_sale(lowered):
                flags.append("Sale type dropped. AUTH_CAPTURE is not in the replacement excerpts.")
        else:
            flags.extend(jwt_claim_flags(blob))
            flags.extend(mle_lock_flags(blob))
            flags.extend(origin_flags(blob, answer_map))
        if kind == "tms":
            if "/tms/v2/customers" not in lowered:
                flags.append("TMS customer path missing. Accept Customer destination uses TMS REST manage.")
            leftover_hosted = (
                "gethostedprofilepage" in lowered.replace("_", "")
                or "accept.authorize.net/customer" in lowered
                or "test.authorize.net/customer" in lowered
            )
            if leftover_hosted:
                flags.append("Authorize.Net Accept Customer hosted profile page is still present.")
            payment_shown = inventoried in {"AIM", "ANET API", "SIM", "DPM", "Accept Hosted", "Accept.js", "Simple Checkout"}
            if not payment_shown and ("/pts/v2/payments" in lowered or "pts/v2/payments" in lowered):
                flags.append(
                    "Payment path present. Accept Customer has no payment action unless a payment product is also shown."
                )
            if "unified checkout" in lowered or "/uc/v1/sessions" in lowered:
                flags.append("Unified Checkout session present. Accept Customer destination is TMS REST manage.")
        leftover_reporting = REPORTING_CALLS.search(blob)
        if leftover_reporting:
            flags.append(
                "Authorize.Net reporting calls are still present. Map each shown method to the related VAS reporting REST call."
            )
        if kind == "reporting":
            if "/pts/v2/payments" in lowered or "pts/v2/payments" in lowered:
                flags.append("Payment path present. Reporting-only code locks to reporting REST, not Payments REST.")
            if "unified checkout" in lowered or "/uc/v1/sessions" in lowered:
                flags.append("Unified Checkout session present. Reporting-only code locks to reporting REST.")
            source_code = str(source_facts.get("code_blob") or source_facts.get("blob") or "")
            if re.search(r"get_?transaction_?details", source_code, re.I) and "/tss/v2/transactions" not in lowered:
                flags.append("getTransactionDetails replacement missing: GET /tss/v2/transactions/{id}.")
            if re.search(
                r"get_?transaction_?list(?:_?for_?customer)?|get_?unsettled_?transaction_?list",
                source_code,
                re.I,
            ) and "/tss/v2/searches" not in lowered:
                flags.append("Transaction list replacement missing: POST /tss/v2/searches.")
            if re.search(r"get_?settled_?batch_?list|get_?batch_?statistics", source_code, re.I) and (
                "/reporting/v3/payment-batch-summaries" not in lowered and "/reporting/v3/reports" not in lowered
            ):
                flags.append(
                    "Settled batch or batch statistics replacement missing: GET /reporting/v3/payment-batch-summaries."
                )
        if kind == "payment":
            if "encryptedrequest" not in lowered or "encryptedresponse" not in lowered:
                flags.append("MLE shapes missing on the direct REST payment.")
            if "rsa-oaep-256" not in lowered:
                flags.append("RSA-OAEP-256 is not named.")
            if "/pts/v2/payments" not in lowered and "pts/v2/payments" not in lowered:
                flags.append("Payment path missing. Direct API destination uses POST /pts/v2/payments.")
            if _inventory_sale_type(source_facts, answer_map) and not _replacement_keeps_sale(lowered):
                flags.append("Sale type dropped. AUTH_CAPTURE is not in the replacement excerpts.")
            follow_on = str(answer_map.get("follow_on") or "").lower()
            if "capture" in follow_on and "/captures" not in lowered:
                flags.append("Follow-on capture path missing after capture was answered.")
            if "refund" in follow_on and "/refunds" not in lowered:
                flags.append("Follow-on refund path missing after refund was answered.")
            if ("void" in follow_on or "reversal" in follow_on) and (
                "/voids" not in lowered and "/reversals" not in lowered
            ):
                flags.append("Follow-on void or reversal path missing after that follow-on was answered.")

        receipt_any = str(answer_map.get("receipt_url") or "")
        cancel_any = str(answer_map.get("cancel_url") or "")
        if receipt_any and normalize_page_url(receipt_any)[0] != "ok" and kind != "uc":
            flags.append(
                "Receipt URL is not ready. Use an https URL with a hostname. "
                "An http URL does not pass this check."
            )
        if cancel_any and normalize_page_url(cancel_any)[0] != "ok" and kind != "uc":
            flags.append(
                "Cancel URL is not ready. Use an https URL with a hostname. "
                "An http URL does not pass this check."
            )
        types_any = (
            answer_map.get("allowedPaymentTypes")
            or answer_map.get("allowed_payment_types")
            or answer_map.get("payment_types")
            or ""
        )
        if types_any and normalize_payment_types(types_any)[0] != "ok" and kind != "uc":
            flags.append(
                "allowedPaymentTypes is not ready. Use a listed payment type such as PANENTRY. "
                "An unknown type such as VISA does not pass this check."
            )

        amount = str(answer_map.get("amount") or source_facts.get("amount") or "")
        amount_dynamic = _amount_answer(answer_map)[0] == "dynamic" or source_facts.get("amount_mode") == "dynamic"
        if amount and not amount_dynamic and amount not in blob:
            flags.append("Amount changed or dropped with no matching answer in the excerpts.")
        flags.extend(_workstream_replacement_flags(source_facts, inventoried, companions, answer_map, blob))
        flags.extend(_assumed_merchant_flags(blob, lowered, answer_map, source_facts, source_blob))
        flags.extend(_copied_anet_solution_flags(blob, source_facts, answer_map))
        partner_now = partner_decision(source_facts, answer_map)
        if partner_now != "yes" and ("solutionid" in lowered or "solution_id" in lowered):
            if partner_now == "no":
                flags.append(
                    "Replacement adds `solutionId` after partner_integration was answered no. "
                    "Do not add `clientReferenceInformation.partner.solutionId` on a merchant path."
                )
            else:
                flags.append(
                    "Replacement adds `solutionId` while partner_integration is unanswered. "
                    "Ask and wait. Do not add `clientReferenceInformation.partner.solutionId` from silence."
                )

        blocked = bool(manual_move) and not ack_ok
        if blocked:
            flags.append(
                "CIM/ARB data-transfer acknowledgment is unanswered. "
                "Existing profile/subscription data needs the official PCI-compliant data transfer before this check can pass. "
                "This guide does not invent those steps."
            )
        if missing_source:
            flags.append(
                "`source_files` is required. CIM or ARB may be present, so this check cannot pass without the source excerpts."
            )
            blocked = True

        passed = not flags and not blocked
        lines = [
            "# Replacement check",
            "",
            "This check reads the excerpts the client passed. It does not rewrite the folder and does not send a payment.",
            "",
            f"- Inventoried product: `{inventoried or 'unidentified'}`",
            f"- Destination used: {resolved}",
            f"- Pass: `{'yes' if passed else 'no'}`",
        ]
        if kind == "uc":
            lines.append("- Unified Checkout session checks: applied.")
        else:
            lines.append("- Unified Checkout session checks: not applied for this destination.")
        if kind == "payment":
            lines.append("- Payment follow-on checks: applied.")
        else:
            lines.append("- Payment follow-on checks: not applied for this destination.")
        if kind == "tms":
            lines.append("- TMS manage checks: applied.")
        else:
            lines.append("- TMS manage checks: not applied for this destination.")
        if kind == "reporting":
            lines.append("- Reporting REST checks: applied.")
        else:
            lines.append("- Reporting REST checks: not applied for this destination.")
        lines.extend(["", "## CIM/ARB acknowledgment", ""])
        if manual_move:
            lines.append("- Detected: " + ", ".join(f"`{name}`" for name in manual_move))
            lines.append(
                "- Existing CIM profiles and ARB subscriptions need the official PCI-compliant data transfer to continue. "
                "This guide does not invent those steps."
            )
            if ack_ok:
                lines.append("- Acknowledgment: received. The official PCI-compliant data transfer is requested separately.")
            else:
                lines.append(
                    "- Acknowledgment: unanswered. Set `answers.cim_arb_manual_move_ack` to `yes` after the user acknowledges. "
                    "`check_replacement` cannot pass until then."
                )
            lines.append(
                "- The code and system changes for TMS and Subscriptions stay in scope. Only the existing stored data waits on the transfer."
            )
        elif missing_source:
            lines.append("- Source excerpts were not passed. CIM or ARB may be present. Pass `source_files`.")
        else:
            lines.append("- No CIM or ARB companion signals were detected in the source excerpts.")
        lines.append("")
        if legacy_refund_note:
            lines.extend(["## Authorize.Net follow-on path", "", f"- {legacy_refund_note}", ""])
        if flags:
            lines.append("## Flags")
            lines.append("")
            for flag in flags:
                lines.append(f"- {flag}")
        else:
            lines.append("No replacement flags from these excerpts.")
        return "\n".join(lines)


DYNAMIC_AMOUNT_ANSWERS = re.compile(r"(?i)\b(?:dynamic|from (?:the )?(?:cart|order|basket|checkout)|cart total|order total|computed|varies)\b")


def _amount_answer(answers: dict[str, Any]) -> tuple[str, str]:
    """(`dynamic` | `fixed` | ``, text) for an amount answer. "from cart total" is a valid answer."""
    raw = str(answers.get("amount") or "").strip()
    if not raw:
        return "", ""
    if DYNAMIC_AMOUNT_ANSWERS.search(raw):
        return "dynamic", raw
    return "fixed", raw


def _carried_lines(facts: dict[str, Any], answers: dict[str, Any]) -> list[str]:
    """What the code shows, then what the merchant answered. Comments and docs never count."""
    from anet_vas_smb_mcp.utils.scan import format_locations

    lines: list[str] = []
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


def _parse_files(files: str) -> list[dict[str, Any]] | str:
    raw = files.strip()
    if not raw:
        return "Pass `files` as a JSON list of {\"path\": \"...\", \"excerpt\": \"...\"}."
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return "Could not parse `files` as JSON. Pass a JSON list of path and excerpt."
    if isinstance(data, dict):
        data = data.get("files") or data.get("items") or []
    if not isinstance(data, list) or not data:
        return "Pass `files` as a non-empty JSON list of path and excerpt."
    parsed: list[dict[str, Any]] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        path = str(item.get("path") or "")
        if is_secret_path_name(path):
            parsed.append({"path": path, "refused": True})
            continue
        excerpt = str(item.get("excerpt") or "")
        truncated = len(excerpt) > EXCERPT_LIMIT
        if truncated:
            excerpt = excerpt[:EXCERPT_LIMIT]
        excerpt, redacted = _redact(excerpt)
        parsed.append(
            {
                "path": path,
                "excerpt": excerpt,
                "truncated": truncated,
                "redacted": redacted,
            }
        )
    return parsed


def _redact(text: str) -> tuple[str, bool]:
    redacted = False

    def replace(match: re.Match[str]) -> str:
        nonlocal redacted
        redacted = True
        quote = match.group(3) or ""
        return f"{match.group(1)}{match.group(2)}{quote}{REDACTION}{quote}"

    text = SECRET_ASSIGN.sub(replace, text)
    # Also mask camelCase, JSON, XML, and setter forms (transactionKey, "SharedSecret": "...").
    text, named = mask_named_values(text)
    return text, redacted or named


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


def resolve_coding_language(language: str = "", files: str = "", answers: str = "") -> tuple[str, str]:
    """Return a language, or a question. Empty language means unanswered."""
    if language.strip():
        return language.strip().lower(), ""
    answer_map = _parse_answers(answers)
    if isinstance(answer_map, str):
        return "", answer_map
    answered = str(answer_map.get("language") or "").strip()
    if answered:
        return answered.lower(), ""
    if files.strip():
        parsed = _parse_files(files)
        if isinstance(parsed, str):
            return "", parsed
        usable = [item for item in parsed if not item.get("refused")]
        if usable:
            found = _unique_inventory_language(_collect_facts(usable))
            if found:
                return found, ""
    return "", language_unanswered_reply()


def _parse_answers(answers: str) -> dict[str, Any] | str:
    if not answers.strip():
        return {}
    try:
        data = json.loads(answers)
    except json.JSONDecodeError:
        return "Could not parse `answers` as JSON. Pass an object of question ids to answers."
    if not isinstance(data, dict):
        return "Pass `answers` as a JSON object."
    return {str(key): data[key] for key in data}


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
        or re.search(r"\b(?:x_email|customer email|billTo\.email)\b", signal_blob, re.I)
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
    payment = "x_amount" in fields_present or bool(values.get("x_amount")) or amount_mode == "dynamic"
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
        from anet_vas_smb_mcp.tools.move_tools import (
            detect_platforms,  # local import: cycle
        )

        if not detect_platforms(code_text, paths):
            language = ""
            browser_language = ""
    from anet_vas_smb_mcp.utils.multitenant import detect_multi_tenant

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


def _mark_plugin_method(facts: dict[str, Any]) -> None:
    from anet_vas_smb_mcp.tools.move_tools import detect_platforms

    platforms = detect_platforms(platform_blob(facts), list(facts.get("paths") or []))
    facts["plugin_method_unnamed"] = any(
        item.get("anet_module_shown") and not item.get("module_product") for item in platforms
    )


# Server routes: Express, ASP.NET controllers, Flask/FastAPI/Django, Spring, Rails, Laravel/Slim.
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
# Card fields on a merchant page: x_card_num, name="card...", id="cardNumber"/"cardCode", Accept.js cardData.
CARD_INPUT_SIGNALS = (
    r"\bx_card_num\b|name=[\"']card|<input[^>]*\bid=[\"'](?:cardNumber|cardCode|card-number|card_number|ccnumber)[\"']"
    r"|\bcardData\s*=\s*\{|\bcardData\s*:\s*\{"
)
# Raw card number reaching the server (PCI scope: the move adds a hosted capture step).
RAW_CARD_ON_SERVER = re.compile(
    r"setCardNumber\(\s*(?:req\.body|request\.|params|\$_POST|cardNumber\b|card_number\b)"
    r"|creditCard\s*=\s*CreditCardType\.new\(\s*card_number|CreditCardType\.new\(\s*card_number",
    re.I,
)
# Amount computed by the code (request, cart, order, variable), not a literal.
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


def _detection_blob(blob: str) -> str:
    """Remove a test assertion that a payment field is absent. Keep the rest of the line."""
    return strip_absence_assertions(blob)


_DISABLED_MODULE_LINE = re.compile(r"""(?im)^.*['"][A-Za-z0-9_\\/-]*authorize[A-Za-z0-9_\\/-]*['"]\s*(?:=>|:)\s*(?:0|false)\b.*$""")
# Any Authorize.Net code signal at all. Without one, there is nothing to move and nothing to ask.
ANET_CODE_SIGNAL = re.compile(
    r"authorize\.net|authorizenet|AuthorizeNet|net\\authorize|net\.authorize|AnetApi|\bx_login\b|\bx_tran_key\b"
    r"|transact\.dll|merchantAuthentication|\bANET_|silent_?post|\bx_(?:trans_id|response_code|relay_url|card_num|fp_hash)\b",
    re.I,
)
# Server charge: createTransactionRequest (any case, SDK class or JSON/XML key) or a charge type.
CHARGE_TYPES = re.compile(
    r"(?<![A-Za-z])(?:auth_?capture|auth_?only|capture_?only|prior_?auth_?capture)_?transaction", re.I
)
CREATE_TRANSACTION = re.compile(r"create_?transaction_?(?:request|controller)|\bcreate_transaction\b", re.I)
AIM_LEGACY = re.compile(r"\bx_tran_key\b", re.I)
ANET_API_HOST = re.compile(
    r"(?:api|apitest)\.authorize\.net/xml/v1/request\.api", re.I
)
SOAP_ENDPOINT = re.compile(
    r"(?:api|apitest)\.authorize\.net/soap|Service\.asmx", re.I
)
# Official SDK markers (PHP, Node, .NET, Java, Python, Ruby). Used for evidence; an import alone is not AIM.
SDK_MARKERS = re.compile(
    r"net\\authorize\\api|ANetEnvironment::|require\(\s*['\"]authorizenet['\"]\s*\)|APIContracts|APIControllers"
    r"|SDKConstants\.endpoint|AuthorizeNet\.Api\.Contracts\.V1|AuthorizeNet\.Api|ApiOperationBase|net\.authorize\.api"
    r"|from\s+authorizenet\s+import|apicontractsv1|AuthorizeNet::API|authorizenet/authorizenet",
    re.I,
)
REPORTING_CALLS = re.compile(
    r"get_?settled_?batch_?list|get_?transaction_?list(?:_?for_?customer)?"
    r"|get_?unsettled_?transaction_?list|get_?transaction_?details|get_?batch_?statistics",
    re.I,
)
SOAP_CHARGE = re.compile(
    r"CreateCustomerProfileTransaction|profileTrans(?:AuthCapture|AuthOnly|CaptureOnly|PriorAuthCapture)"
    r"|CreateTransaction",
    re.I,
)
ANET_DOC_MENTION = re.compile(
    r"createTransactionRequest|ARBCreateSubscriptionRequest|createCustomerProfileRequest|Accept\.js|Accept Hosted"
    r"|Authorize\.Net|Virtual Terminal|Silent Post",
    re.I,
)


def _without_disabled_modules(blob: str) -> str:
    """Drop `'Magento_AuthorizenetX' => 0` lines: a disabled module is not an active integration."""
    return _DISABLED_MODULE_LINE.sub("", str(blob or ""))


def _code_detection_blob(facts: dict[str, Any]) -> str:
    raw = facts.get("code_blob") if "code_blob" in facts else facts.get("blob")
    return _detection_blob(_without_disabled_modules(str(raw or "")))


def platform_blob(facts: dict[str, Any]) -> str:
    """Code (docs left out) with disabled-module lines kept, so a disabled module reads as disabled."""
    raw = facts.get("code_blob") if "code_blob" in facts else facts.get("blob")
    return str(raw or "")


def has_anet_code_signal(facts: dict[str, Any]) -> bool:
    """Any Authorize.Net signal in code (comments and docs do not count)."""
    from anet_vas_smb_mcp.utils.workstreams import SIGNALS

    raw = facts.get("fact_blob") if "fact_blob" in facts else facts.get("blob")
    blob = _detection_blob(_without_disabled_modules(str(raw or "")))
    return bool(ANET_CODE_SIGNAL.search(blob) or re.search(SIGNALS["gateway_name_code"], blob, re.I))


def _module_product(facts: dict[str, Any]) -> tuple[str, str]:
    from anet_vas_smb_mcp.tools.move_tools import (
        detect_platforms,  # local import: move_tools imports this module
    )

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
    invoicing = bool(
        re.search(r"createInvoice|sendInvoice|invoiceNumber|/invoicing/", blob, re.I)
    )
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
    if invoicing and not sim:
        evidence.append("Invoicing signal present")
        return "Invoicing", evidence, []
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
    if accept_customer and not (anet_api or aim_legacy or soap or sim or dpm or accept_js or accept_hosted or simple or invoicing or silent or relay):
        evidence.append(
            "Accept Customer hosted CIM form shown. CIM stays the companion. "
            "No payment product is named. Destination is TMS REST manage. No payment action."
        )
        return "Accept Customer", evidence, missing
    if hint.strip():
        missing.append("Hint was not enough. Detection needs the source signals.")
    from anet_vas_smb_mcp.utils.workstreams import SIGNALS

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
    invoicing = bool(re.search(r"createInvoice|sendInvoice|invoiceNumber|/invoicing/", blob, re.I))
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
    if invoicing and not sim:
        found.append("Invoicing")
    if silent:
        found.append("Silent Post")
    if relay:
        found.append("Relay Response")
    if reporting and not stored and not found:
        found.append(REPORTING_PRODUCT)
    if accept_customer:
        found.append("Accept Customer")
    # Keep order, drop duplicates.
    unique: list[str] = []
    for name in found:
        if name not in unique:
            unique.append(name)
    return unique


def mixed_tree_products(facts: dict[str, Any]) -> list[str]:
    """Mixed only when independent payment families share one tree.

    Relay Response, Silent Post, invoicing fields, and a server charge beside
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
    direct = [name for name in products if name in {"AIM", "ANET API"}]
    if direct and not hosted:
        families.extend(direct)
    if "Invoicing" in products and not hosted and not direct and "Simple Checkout" not in products:
        families.append("Invoicing")
    unique: list[str] = []
    for name in families:
        if name not in unique:
            unique.append(name)
    return unique if len(unique) > 1 else []


def mixed_tree_reply(products: list[str]) -> str:
    named = ", ".join(f"`{name}`" for name in products)
    return (
        "# Mixed tree\n\n"
        "The excerpts show more than one Authorize.Net payment product: "
        f"{named}. Do not pick one product. Scan one integration folder at a time.\n"
    )


REPORTING_PRODUCT = "Reporting"
NON_PAYMENT_PRODUCTS = {REPORTING_PRODUCT}


def _open_questions(product: str, facts: dict[str, Any], answers: dict[str, Any]) -> list[dict[str, Any]]:
    """Open questions, each tagged `stage`: `start` (needed to build in Sandbox) or `go_live`.

    No Authorize.Net code at all -> nothing to ask. A platform plugin swap asks no code questions.
    Values the code already shows (dynamic amount, return/cancel URLs in config) are not asked.
    """
    facts = facts or {}
    companions = list(facts.get("companions") or [])
    code_product = str(facts.get("code_product") or product or "").strip() or "unidentified"
    ws_ids = workstream_ids(product, facts, companions, answers) if facts else []
    signal = has_anet_code_signal(facts) if facts else False
    from anet_vas_smb_mcp.utils.questionnaire import wants_move_assessment

    if (
        facts.get("paths")
        and code_product in {"unidentified", ""}
        and not companions
        and not signal
        and "plugin_swap" not in ws_ids
        and not facts.get("partner_shown")
        and not wants_move_assessment(answers)
    ):
        return []
    custom_beside_plugin = any(
        ws in ws_ids for ws in ("checkout", "server_charge", "webhooks", "reporting")
    )
    if "plugin_swap" in ws_ids and not custom_beside_plugin:
        keep = {
            "product",
            "partner_integration",
            "vas_solution_id",
            "cim_arb_manual_move_ack",
            *QUESTIONNAIRE_IDS,
        }
        questions = [q for q in _open_questions_core(product, facts, answers) if q["id"] in keep]
    else:
        questions = _open_questions_core(product, facts, answers)
        drop: set[str] = set()
        if facts.get("amount_mode") == "dynamic":
            drop.add("amount")
        if facts.get("receipt_url"):
            drop.add("receipt_url")
        if facts.get("cancel_url"):
            drop.add("cancel_url")
        if facts.get("multi_tenant"):
            from anet_vas_smb_mcp.utils.multitenant import PER_TRANSACTION_QUESTIONS

            drop.update(PER_TRANSACTION_QUESTIONS)
        questions = [q for q in questions if q["id"] not in drop]
        answered = set(normalize_answer_set(answers)["ready_keys"])
        have = {q["id"] for q in questions}
        if "webhooks" in ws_ids and product not in {"Silent Post", "Relay Response"}:
            if "webhook_url" not in answered and "webhook_url" not in have:
                questions.append(
                    {
                        "id": "webhook_url",
                        "question": "The code has a Silent Post, Authorize.Net webhook, or relay handler. What https URL should receive the VAS webhooks?",
                        "required": True,
                    }
                )
            if "health_check_url" not in answered and "health_check_url" not in have:
                questions.append(
                    {"id": "health_check_url", "question": "What healthCheckUrl should the VAS webhook subscription use?", "required": True}
                )
    have = {q["id"] for q in questions}
    for item in questionnaire_questions(code_product, facts, answers, has_signal=signal):
        if item["id"] not in have:
            questions.append(item)
            have.add(item["id"])
    for question in questions:
        question["stage"] = question_stage(str(question["id"]))
    return questions


def question_groups(questions: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    start = [q for q in questions if q.get("stage", question_stage(str(q.get("id")))) == "start"]
    later = [q for q in questions if q not in start]
    return start, later


def grouped_question_lines(questions: list[dict[str, Any]]) -> list[str]:
    """`### Needed to start` then `### Needed before go-live`, one `- `id`: text` line each."""
    start, later = question_groups(questions)
    lines = ["### Needed to start", ""]
    lines.extend(f"- `{q['id']}`: {q['question']}" for q in start)
    if not start:
        lines.append("- None. The Sandbox build can start.")
    if later:
        lines.extend(["", "### Needed before go-live", ""])
        lines.extend(f"- `{q['id']}`: {q['question']}" for q in later)
    return lines


def _open_questions_core(product: str, facts: dict[str, Any], answers: dict[str, Any]) -> list[dict[str, Any]]:
    state = normalize_answer_set(answers)
    answered = set(state["ready_keys"])
    questions: list[dict[str, Any]] = []

    def add(qid: str, text: str, required: bool) -> None:
        if qid not in answered:
            questions.append({"id": qid, "question": text, "required": required})

    if not facts.get("environment") and "environment" not in answered:
        add("environment", "The source does not show Sandbox or Production. Which environment should the replacement draft first?", True)
    if not facts.get("language") and "language" not in answered:
        add("language", "The source does not show the implementation language. Which language should the coding start use?", True)
    if (not facts.get("jwt_form") and "jwt_form" not in answered) or "jwt_form" in state["invalid"]:
        add(
            "jwt_form",
            "Which JWT form should the replacement use: P12 certificate, shared secret key pair, or REST Client SDK? "
            "JWT is the only auth. No form is assumed. The code did not show the form.",
            True,
        )
    form_answer = str(answers.get("jwt_form") or facts.get("jwt_form") or "").strip().lower()
    if form_answer in {"rest_sdk", "sdk", "rest client sdk"}:
        add(
            "sdk_signing_key",
            "Which signing key should the REST Client SDK use: P12 certificate or shared secret key pair? "
            "The SDK does not replace those keys. Ask and wait.",
            True,
        )
        add(
            "sdk_new_package",
            "Does this environment ban a new package? Answer yes or no. Wait before the coding start assumes the REST Client SDK can be installed.",
            True,
        )
        add(
            "sdk_tls_proxy",
            "Does this environment use a TLS-inspecting proxy? Answer yes or no. Wait before the coding start assumes the REST Client SDK can reach the locked host.",
            True,
        )
    dest_now = destination_id(product, facts, answers=answers)
    hosted_start = is_hosted_uc_product(product) or dest_now == "unified_checkout"
    flex_start = dest_now == "flex"
    if hosted_start or flex_start:
        fields = set(facts.get("fields_present") or [])
        for qid, text, required in SIM_QUESTIONS:
            if flex_start and qid == "checkout_layout":
                continue
            if qid == "country" and facts.get("country"):
                continue
            if qid == "locale" and facts.get("locale"):
                continue
            if qid == "origin" and facts.get("origin"):
                continue
            if qid == "receipt_url" and "x_receipt_link_url" in fields:
                continue
            if qid == "cancel_url" and "x_cancel_url" in fields:
                continue
            companion_ids = {str(item.get("id") or "") for item in facts.get("companions") or []}
            if qid == "payer_auth" and (facts.get("payer_auth_shown") or "payer_authentication" in companion_ids):
                continue
            if qid == "save_credentials" and (facts.get("saved_cards_shown") or "CIM" in companion_ids):
                continue
            if qid == "send_receipt_email" and facts.get("receipt_email_shown"):
                continue
            question_text = _shape_question(product, qid, text, facts)
            if flex_start:
                from anet_vas_smb_mcp.utils.destination import rewrite_flex_text

                question_text = rewrite_flex_text(question_text)
            add(qid, question_text, required)
        if not facts.get("currency"):
            add("currency", "Neither the form nor the page shows a currency. What currency should the session use?", True)
        if not facts.get("amount"):
            add("amount", "The source does not show an amount. What amount should the session use?", True)
        code_now = str(facts.get("code_product") or product or "")
        if code_now in {"unidentified", ""}:
            add(
                "product",
                "The excerpts did not identify the product. Which Authorize.Net integration is this? This answer is a user claim, not a code signal.",
                True,
            )
        if "locale" in state["invalid"]:
            rewritten = False
            for item in questions:
                if item["id"] == "locale":
                    item["question"] = (
                        "That answer is not a locale tag. Confirm a locale tag such as en_US. "
                        "Do not store the language word."
                    )
                    rewritten = True
                    break
            if not rewritten:
                add(
                    "locale",
                    "That answer is not a locale tag. Confirm a locale tag such as en_US. Do not store the language word.",
                    True,
                )
        if any(key in state["invalid"] for key in ("origin", "targetorigins", "https_origin")):
            rewritten = False
            for item in questions:
                if item["id"] == "origin":
                    item["question"] = (
                        "That origin is not ready. Use an https hostname, https://localhost, "
                        "or a changing public https origin runtime rule. Do not use http or an IP address."
                    )
                    rewritten = True
                    break
            if not rewritten:
                add(
                    "origin",
                    "That origin is not ready. Use an https hostname, https://localhost, or a changing public https origin runtime rule. Do not use http or an IP address.",
                    True,
                )
        version_raw = answers.get("client_version") or answers.get("clientVersion") or ""
        if version_raw and normalize_client_version(version_raw)[0] == "invalid":
            add(
                "client_version",
                "clientVersion pin must be MAJOR or MAJOR.MINOR. Free-text such as exclude is not a pin. Omit is the default.",
                True,
            )
        menu_invalid = {
            "checkout_layout": (
                "That layout is not ready. Answer embedded widget, Pay button, or card fields."
            ),
            "add_payment_types": (
                "That payment-type answer is not ready. Answer yes or no. Silence is not a no. "
                "Card-only stays card-only until the merchant adds types."
            ),
            "save_credentials": "That saved-card answer is not ready. Answer yes or no.",
            "payer_auth": "That 3-D Secure answer is not ready. Answer yes or no.",
            "send_receipt_email": "That receipt-email answer is not ready. Answer yes or no.",
            "fulfillment_needs_webhook": (
                "That fulfillment answer is not ready. Answer wait or webhook. Do not add a webhook from silence."
            ),
        }
        for key, text in menu_invalid.items():
            if key not in state["invalid"]:
                continue
            rewritten = False
            for item in questions:
                if item["id"] == key:
                    item["question"] = text
                    rewritten = True
                    break
            if not rewritten:
                add(key, text, True)
    elif product in {"AIM", "ANET API"} or dest_now == "rest_api":
        if not facts.get("x_type"):
            add("capture", "The source does not show AUTH_CAPTURE or AUTH_ONLY. Should the VAS payment capture, or authorize only?", True)
        if not facts.get("billing_shown"):
            add("bill_to", "The source does not show bill-to fields. Does this payment need bill-to for AVS? Answer yes or no, and give the fields if yes.", True)
        add("follow_on", "The source does not show follow-on capture, refund, or void. Which of those does the replacement need?", True)
        if not facts.get("amount") and facts.get("amount_mode") != "dynamic":
            add("amount", "The source does not show an amount. What amount should the payment use?", True)
        if not facts.get("currency"):
            add("currency", "The source does not show a currency. What currency should the payment use?", True)
    elif product == "Simple Checkout":
        if not facts.get("link_shape"):
            add("link_shape", "The source does not show button, link, or QR. Which one should Pay by Link use?", True)
        add("amount_mode", "Should Pay by Link keep a fixed amount, or let the payer set the amount?", True)
    elif product == "Invoicing":
        add("invoices", "Which open invoices and templates should be recreated?", True)
    elif product in {"Silent Post", "Relay Response"}:
        add("webhook_url", "What https webhook URL should receive the VAS events?", True)
        add("webhook_events", "Which official webhook events should the subscription use?", True)
        add("health_check_url", "What healthCheckUrl should the subscription use?", True)
    elif product in {"unidentified", ""}:
        add("product", "The excerpts did not identify the product. Which Authorize.Net integration is this?", True)
    blob = str(facts.get("code_blob") or facts.get("blob") or "")
    if SOAP_ENDPOINT.search(blob) and SOAP_CHARGE.search(blob) and product not in {"AIM", "ANET API"}:
        add(
            "soap_charge_api",
            "The excerpts show SOAP used as a charge API. SOAP is not the Payment API. "
            "Which current integration should this charge use? Do not invent a SOAP payment destination.",
            True,
        )
    if not facts.get("partner_shown"):
        add(
            "partner_integration",
            "The code and the answers do not show a partner or technology-partner integration. "
            "Is this a partner integration? Do not add `clientReferenceInformation.partner.solutionId` "
            "because a usual partner option exists. OAuth stays out. Answer yes or no.",
            True,
        )
    if facts.get("multi_tenant"):
        add(
            "vas_boarding_scope",
            "The code holds Authorize.Net credentials per tenant. Is VAS SMB boarding or partner onboarding of your "
            "merchants in scope for this move, or does each tenant bring its own VAS SMB credentials? This MCP does not "
            "invent a boarding API; ask the partner team for the official partner onboarding documentation.",
            True,
        )
    if partner_decision(facts, answers) == "yes" and not str(answers.get("vas_solution_id") or answers.get("solutionId") or "").strip():
        add(
            "vas_solution_id",
            "A partner or technology-partner path is shown or answered yes. What VAS `solutionId` should "
            "`clientReferenceInformation.partner.solutionId` use? Do not copy an Authorize.Net solution id. Ask and wait.",
            True,
        )
    if not facts.get("secret_stores"):
        add(
            "secret_store",
            "The excerpts do not show the merchant secret store. Where should `VAS_SMB_*` names be placed? "
            "Do not write a new secret-file layout. Do not copy `.env.example` to `.env` unless that is the store you name.",
            True,
        )
    if str(answers.get("fulfillment_needs_webhook") or "").lower() in {"webhook", "yes"}:
        add("webhook_url", "Fulfillment needs a webhook. What https webhook URL should the subscription use?", True)
        add("health_check_url", "What healthCheckUrl should the webhook subscription use?", True)
    from anet_vas_smb_mcp.utils.questionnaire import saved_cards_claimed

    manual_move = companions_need_manual_move(list(facts.get("companions") or []))
    if saved_cards_claimed(answers) and not manual_move:
        manual_move = ["claimed saved cards or subscriptions"]
    if str(facts.get("code_product") or product or "") == "Accept Customer" and "CIM" not in manual_move:
        manual_move = list(manual_move) + ["CIM"]
    if manual_move and not cim_arb_ack_answered(answers):
        named = " and ".join(manual_move)
        add(
            "cim_arb_manual_move_ack",
            f"{'Inventory detected' if named != 'claimed saved cards or subscriptions' else 'The user claimed'} {named}. "
            "Acknowledge that the official PCI-compliant data transfer of existing "
            "profile/subscription data is required before `check_replacement` can pass. "
            "This guide does not invent those steps. Answer yes to acknowledge.",
            True,
        )
    return questions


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
    "simple checkout": "Simple Checkout",
    "invoicing": "Invoicing",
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


def _resolved_destination(value: Any, locked: str, product: str) -> str:
    return _plan_destination(value, locked, product)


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
    if product == "Invoicing" or "invoicing" in confirmed:
        return "invoicing"
    if product in {"AIM", "ANET API"} or "direct custom api" in confirmed:
        return "payment"
    if product == "Accept Customer" or "tms rest" in confirmed or confirmed.startswith("tms"):
        return "tms"
    if product == "Reporting" or "reporting rest" in confirmed:
        return "reporting"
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


ANET_NEW_PAYMENT_TYPES = (
    "authcapturetransaction",
    "authonlytransaction",
    "captureonlytransaction",
    "priorauthcapturetransaction",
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


def _is_legacy_refund_only(lowered: str) -> bool:
    """True when the remaining Authorize.Net calls only refund or void older payments."""
    if not re.search(r"refundtransaction|voidtransaction", lowered):
        return False
    return not any(token in lowered for token in ANET_NEW_PAYMENT_TYPES)


def _legacy_refund_answered(answers: dict[str, Any]) -> bool:
    for key in LEGACY_REFUND_KEYS:
        value = str(answers.get(key) or "").strip().lower()
        if value in YES_ANSWERS or value in {"refund_only", "refund only"}:
            return True
    return False


def _has_anet_payment_path(lowered: str) -> bool:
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
    key = str(value or "").strip().lower()
    if key in {"sandbox", "cas", "test"}:
        return "Sandbox", ApiHosts.VAS_CAS
    if key in {"production", "live"}:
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


def _detect_secret_stores(blob: str) -> list[str]:
    found: list[str] = []
    for label, pattern in SECRET_STORE_SIGNALS:
        if re.search(pattern, blob) and label not in found:
            found.append(label)
    return found


def partner_decision(facts: dict[str, Any], answers: dict[str, Any]) -> str:
    if facts.get("partner_shown"):
        return "yes"
    raw = str(
        answers.get("partner_integration")
        or answers.get("partner")
        or answers.get("is_partner")
        or ""
    ).strip().lower()
    if raw in YES_ANSWERS:
        return "yes"
    if raw in NO_ANSWERS:
        return "no"
    return ""


def secret_store_decision(facts: dict[str, Any], answers: dict[str, Any]) -> list[str]:
    answered = str(answers.get("secret_store") or "").strip()
    if answered:
        return [answered]
    return list(facts.get("secret_stores") or [])


def _constraint_lines(facts: dict[str, Any], answers: dict[str, Any]) -> list[str]:
    lines: list[str] = []
    partner = partner_decision(facts, answers)
    if partner == "yes":
        lines.append(
            "- Partner integration: yes. Keep `VAS_SMB_SOLUTION_ID` as a placeholder on "
            "`clientReferenceInformation.partner.solutionId`. Do not invent the value."
        )
    elif partner == "no":
        lines.append(
            "- Partner integration: no. Do not add `clientReferenceInformation.partner.solutionId`."
        )
    else:
        lines.append(
            "- Partner integration: unanswered. Ask before requiring "
            "`clientReferenceInformation.partner.solutionId`. OAuth stays out."
        )
    stores = secret_store_decision(facts, answers)
    if stores:
        lines.append("- Secret store: " + ", ".join(f"`{name}`" for name in stores))
        lines.append("- Place `VAS_SMB_*` names in that store. Do not write a new secret-file layout.")
    else:
        lines.append(
            "- Secret store: unanswered. Ask before a coding start writes config. "
            "Do not copy `.env.example` to `.env` unless that is the store the inventory showed."
        )
    lines.extend(ready_lines(answers, facts))
    product = ""
    if facts:
        code_product, _evidence, _missing = _detect_product(facts, "")
        facts = dict(facts)
        facts["companions"] = facts.get("companions") or _detect_companions(facts, "")
        facts["code_product"] = code_product
        from anet_vas_smb_mcp.utils.questionnaire import walk_product

        product = walk_product(code_product, answers)
    questions = _open_questions(product or "unidentified", facts, answers) if facts else []
    ready = ready_bit(product or "unidentified", facts, answers, questions) if facts else False
    lines.append(f"- Ready for coding start: `{'yes' if ready else 'no'}`")
    return lines


def replacement_constraint_lines(files: str = "", answers: str = "") -> list[str] | str:
    answer_map = _parse_answers(answers)
    if isinstance(answer_map, str):
        return answer_map
    facts: dict[str, Any] = {}
    if files.strip():
        parsed = _parse_files(files)
        if isinstance(parsed, str):
            return parsed
        usable = [item for item in parsed if not item.get("refused")]
        if usable:
            facts = _collect_facts(usable)
    return _constraint_lines(facts, answer_map)


def _map_concept(product: str) -> str:
    return {
        "SIM": "SIM",
        "DPM": "DPM",
        "AIM": "AIM",
        "ANET API": "ANET API",
        "Simple Checkout": "Simple Checkout",
        "Invoicing": "Invoicing",
        "Silent Post": "Silent Post",
        "Relay Response": "Relay Response",
        "Accept Hosted": "Accept Hosted",
        "Accept.js": "Accept.js",
        "Reporting": "Reporting",
        "Accept Customer": "Accept Customer",
    }.get(product, "")

"""Offline payload, JWT, capture-context, and response-code checks.

These tools never send a payment, never call a VAS host, and never keep a
secret. Unsigned JSON only. A pasted signature, P12, or PAN is masked.
"""

from __future__ import annotations

import json
import re
import time
from typing import Any

from anet_vas_smb_mcp.config.schemas import RETIRED_PATHS
from anet_vas_smb_mcp.utils.catalog import load_catalog_endpoints, load_guidance_catalog
from anet_vas_smb_mcp.utils.constants import ApiHosts
from anet_vas_smb_mcp.utils.mle import applicability_for_row, resolve_endpoint
from anet_vas_smb_mcp.utils.ready_answers import (
    normalize_client_version,
    normalize_origin,
)
from anet_vas_smb_mcp.utils.redact import (
    find_named_secrets,
    find_pans,
    find_pems,
    mask_text,
)
from anet_vas_smb_mcp.utils.untrusted import quote_untrusted

_JWT_PARTS = re.compile(r"^[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$")
_DIGEST = re.compile(r"^SHA-256=[A-Za-z0-9+/=]+$")
_ALLOWED_ENCODED_KEYS = frozenset(
    {"encryptedRequest", "digest", "clientLibraryIntegrity", "jti", "kid"}
)
_SECRET_REFUSAL = (
    "# Check refused\n\n"
    "The input looks like it contains a secret, signature, or card number. "
    "Those values are not echoed. Rotate a pasted key. Pass placeholders only."
)


def _parse_json_object(raw: str, label: str) -> dict[str, Any] | str:
    text = (raw or "").strip()
    if not text:
        return f"# Check refused\n\nPass {label} as a JSON object. This tool does not invent values."
    if _JWT_PARTS.match(text):
        return (
            "# Check refused\n\n"
            "Pass decoded unsigned JSON, not a compact JWT with a signature. "
            "This tool does not accept or store a signature."
        )
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return f"# Check refused\n\nCould not parse {label} as JSON."
    if not isinstance(data, dict):
        return f"# Check refused\n\n{label} must be a JSON object."
    return data


def _json_string_values(value: Any, key: str = "") -> list[str]:
    found: list[str] = []
    if isinstance(value, dict):
        for child_key, child in value.items():
            found.extend(_json_string_values(child, str(child_key)))
        return found
    if isinstance(value, list):
        for child in value:
            found.extend(_json_string_values(child, key))
        return found
    if isinstance(value, str) and key not in _ALLOWED_ENCODED_KEYS:
        found.append(value)
    return found


def _secret_refusal(raw: str) -> str:
    text = raw or ""
    if find_pems(text):
        return _SECRET_REFUSAL
    stripped = text.strip()
    if stripped[:1] in {"{", "["}:
        try:
            data = json.loads(stripped)
        except json.JSONDecodeError:
            data = None
        if data is not None:
            if find_named_secrets(stripped) or find_pans(stripped):
                return _SECRET_REFUSAL
            for item in _json_string_values(data):
                if mask_text(item) != item:
                    return _SECRET_REFUSAL
            return ""
    masked = mask_text(text)
    if masked != text:
        return _SECRET_REFUSAL
    return ""


def _retired_endpoint(path_text: str) -> bool:
    needle = " ".join((path_text or "").split())
    path_only = needle.split(" ", 1)[-1] if needle else ""
    for retired in RETIRED_PATHS:
        pattern = "^" + re.escape(retired).replace(r"\{id\}", r"[^/]+").replace(r"\{captureId\}", r"[^/]+") + "$"
        if re.fullmatch(pattern, path_only) or path_only == retired or retired in needle:
            return True
    return False


def _find_catalog_endpoint(endpoint: str) -> dict[str, Any] | None:
    needle = " ".join((endpoint or "").split())
    if not needle:
        return None
    catalog = load_catalog_endpoints()
    lowered = needle.lower()
    for row in catalog.get("endpoints") or []:
        if not isinstance(row, dict):
            continue
        label = f"{str(row.get('method') or '').upper()} {row.get('path')}"
        aliases = [str(item).lower() for item in (row.get("aliases") or [])]
        if lowered == label.lower() or lowered == str(row.get("id") or "").lower() or lowered in aliases:
            return row
    return None


def _nested_get(payload: dict[str, Any], dotted: str) -> Any:
    current: Any = payload
    for part in dotted.replace("[]", "").split("."):
        if not part:
            continue
        if isinstance(current, dict) and part in current:
            current = current[part]
            continue
        return None
    return current


def validate_request_payload(endpoint: str = "", payload: str = "", answers: str = "") -> str:
    """Validate a draft placeholder payload against the bundled catalog."""
    refusal = _secret_refusal(payload) or _secret_refusal(answers)
    if refusal:
        return refusal
    parsed = _parse_json_object(payload, "payload")
    if isinstance(parsed, str):
        return parsed
    path_text = (endpoint or "").strip()
    findings: list[str] = []
    notes: list[str] = []
    if _retired_endpoint(path_text):
        findings.append("This path is retired. Do not send a request to a retired capture refund, capture void, or TMS v1 payment-instrument path.")
    row = _find_catalog_endpoint(path_text)
    encrypted = "encryptedRequest" in parsed
    if row is None:
        findings.append(
            f"Unknown or unlisted endpoint {quote_untrusted(path_text)}. "
            "Call `get_catalog_endpoint` for a listed path. This tool does not invent a path."
        )
    else:
        for field in row.get("required") or []:
            if encrypted:
                break
            if not isinstance(field, dict):
                continue
            if str(field.get("requirement") or "") != "required":
                continue
            name = str(field.get("name") or "")
            if not name:
                continue
            value = parsed.get(name)
            if value is None:
                value = _nested_get(parsed, name)
            if value in (None, "", [], {}):
                findings.append(f"Missing required property `{name}`.")
        origins = parsed.get("targetOrigins")
        if origins is not None:
            values = origins if isinstance(origins, list) else [origins]
            for origin in values:
                status, _stored = normalize_origin(str(origin))
                if status == "invalid" or not str(origin).startswith("https://"):
                    findings.append(
                        f"targetOrigins value {quote_untrusted(origin)} is not an https page origin."
                    )
        if "clientVersion" in parsed:
            pin_status, _stored = normalize_client_version(str(parsed.get("clientVersion") or ""))
            if pin_status == "invalid" or str(parsed.get("clientVersion") or "").strip().lower() == "exclude":
                findings.append(
                    "clientVersion is omit by default. An optional pin is MAJOR or MAJOR.MINOR only. "
                    "`exclude` is not a pin."
                )
        method = str(row.get("method") or "").upper()
        path = str(row.get("path") or "")
        mle_row = resolve_endpoint(f"{method} {path}")
        if isinstance(mle_row, dict) and not mle_row.get("ambiguous"):
            applied = applicability_for_row(mle_row)
            request_rule = str(applied.get("guide_request") or "")
            response_rule = str(applied.get("guide_response") or "")
            needs_request = request_rule in {"mandatory", "required by this guide"}
            if needs_request and "encryptedRequest" not in parsed:
                findings.append(
                    "This endpoint needs request MLE. The body should be an `encryptedRequest` envelope, "
                    "not a plaintext payment payload."
                )
            if "encryptedRequest" in parsed and not needs_request and request_rule in {"N/A", "Not Enabled"}:
                findings.append(
                    f"Request MLE is {request_rule} on this endpoint. Do not send `encryptedRequest`."
                )
            if response_rule in {"mandatory", "required by this guide"}:
                notes.append(
                    "Response MLE applies. Expect `encryptedResponse` and decrypt it. "
                    "Do not log the decrypted body."
                )
    blob = json.dumps({key: value for key, value in parsed.items() if key != "encryptedRequest"})
    if find_named_secrets(blob) or find_pans(blob):
        findings.append("The payload still looks like it contains a PAN or secret after parse. Use placeholders.")
    lines = [
        "# Payload check",
        "",
        "- Offline only. This tool does not send a payment and does not call a VAS host.",
        f"- Endpoint: {quote_untrusted(path_text or '(none)')}",
        "",
    ]
    if findings:
        lines.append("## Findings")
        lines.append("")
        lines.extend(f"- {item}" for item in findings)
    else:
        lines.append("No catalog, origin, MLE, or secret findings on this draft payload.")
    if notes:
        lines.extend(["", "## Notes", ""])
        lines.extend(f"- {item}" for item in notes)
    lines.extend(["", "Placeholders are not merchant answers."])
    return "\n".join(lines) + "\n"


def inspect_jwt_structure(
    header_json: str = "",
    claims_json: str = "",
    method: str = "",
    path: str = "",
    environment: str = "sandbox",
) -> str:
    """Lint unsigned JWT headers and claims for common 401 causes."""
    for raw in (header_json, claims_json):
        refusal = _secret_refusal(raw)
        if refusal:
            return refusal
        if "signature" in (raw or "").lower() and _JWT_PARTS.match((raw or "").strip()):
            return (
                "# Check refused\n\n"
                "Pass decoded unsigned JSON. This tool does not accept a signature."
            )
    header = _parse_json_object(header_json, "header_json")
    if isinstance(header, str):
        return header
    claims = _parse_json_object(claims_json, "claims_json")
    if isinstance(claims, str):
        return claims
    if any(key.lower() in {"signature", "secret", "secretkey", "privatekey"} for key in list(header) + list(claims)):
        return (
            "# Check refused\n\n"
            "Header or claims include a secret or signature field. Remove it and pass unsigned JSON only."
        )
    findings: list[str] = []
    env = (environment or "sandbox").strip().lower()
    expected_host = ApiHosts.VAS_PRODUCTION_HOSTNAME if env in {"production", "prod", "live"} else ApiHosts.VAS_CAS_HOSTNAME
    try:
        iat = int(str(claims.get("iat")))
        exp = int(str(claims.get("exp")))
        if exp - iat > 120:
            findings.append("`exp - iat` is greater than 120 seconds.")
        if exp <= iat:
            findings.append("`exp` must be after `iat`.")
    except (TypeError, ValueError):
        findings.append("`iat` and `exp` must be Unix seconds.")
    request_method = str(claims.get("request-method") or "")
    asked_method = (method or request_method).strip()
    if request_method and request_method != request_method.lower():
        findings.append("`request-method` must be lowercase.")
    if asked_method and request_method and request_method.lower() != asked_method.lower():
        findings.append("`request-method` does not match the method argument.")
    version = str(claims.get("v-c-jwt-version") or "")
    if version != "2":
        findings.append('Missing or wrong `v-c-jwt-version`. It must be `"2"`.')
    host = str(claims.get("request-host") or "")
    if host != expected_host:
        findings.append(
            f"`request-host` is {quote_untrusted(host or '(missing)')}. "
            f"For {env or 'sandbox'} it must be `{expected_host}`."
        )
    resource = str(claims.get("request-resource-path") or "")
    asked_path = (path or "").strip()
    if asked_path and resource and resource != asked_path:
        findings.append("`request-resource-path` does not match the path argument.")
    method_key = (asked_method or request_method).upper()
    digest = claims.get("digest")
    if method_key in {"GET", "DELETE"}:
        if digest:
            findings.append("`digest` must be absent on GET and DELETE.")
    elif method_key in {"POST", "PUT", "PATCH"}:
        if not digest:
            findings.append("`digest` is required on a body method.")
        elif not _DIGEST.match(str(digest)):
            findings.append("`digest` must look like `SHA-256=...`.")
        if str(claims.get("digestAlgorithm") or "") not in {"", "SHA-256"}:
            findings.append("`digestAlgorithm` must be `SHA-256` when present.")
    iss = str(claims.get("iss") or "")
    merchant = str(claims.get("v-c-merchant-id") or "")
    if iss and merchant and iss != merchant:
        findings.append("`iss` and `v-c-merchant-id` do not match.")
    if str(header.get("alg") or "") and str(header.get("alg")) not in {"HS256", "RS256"}:
        findings.append("`alg` must be HS256 for a shared secret or RS256 for P12.")
    lines = [
        "# JWT structure check",
        "",
        "- Unsigned headers and claims only. This tool does not sign, send, or store a JWT.",
        f"- Environment: {quote_untrusted(env or 'sandbox')}",
        "",
    ]
    if findings:
        lines.append("## Findings")
        lines.append("")
        lines.extend(f"- {item}" for item in findings)
    else:
        lines.append("No common 401 structure findings on these unsigned claims.")
    return "\n".join(lines) + "\n"


def inspect_uc_capture_context(claims_json: str = "", expected_origin: str = "", now: int | None = None) -> str:
    """Inspect decoded Unified Checkout capture-context claims."""
    refusal = _secret_refusal(claims_json) or _secret_refusal(expected_origin)
    if refusal:
        return refusal
    claims = _parse_json_object(claims_json, "claims_json")
    if isinstance(claims, str):
        return claims
    findings: list[str] = []
    if "exp" not in claims:
        findings.append("Capture-context claims have no `exp`. An expired context fails the browser mount.")
    else:
        try:
            exp = int(str(claims.get("exp")))
        except (TypeError, ValueError):
            findings.append("Capture-context `exp` must be an integer Unix timestamp.")
        else:
            current = int(time.time() if now is None else now)
            if exp <= current:
                findings.append("Capture-context `exp` is expired. An expired context fails the browser mount.")
    ctx = claims.get("ctx")
    data: dict[str, Any] = {}
    if isinstance(ctx, list) and ctx and isinstance(ctx[0], dict):
        maybe = ctx[0].get("data")
        if isinstance(maybe, dict):
            data = maybe
    elif isinstance(claims.get("data"), dict):
        data = claims["data"]
    origins = data.get("targetOrigins") or claims.get("targetOrigins") or []
    if not origins:
        findings.append("No `ctx[].data.targetOrigins`. A missing origin can cause `session_400` or a mount failure.")
    expected = (expected_origin or "").strip()
    if expected:
        status, stored = normalize_origin(expected)
        if status == "invalid":
            findings.append("expected_origin is not a usable https page origin.")
        else:
            listed = [str(item) for item in (origins if isinstance(origins, list) else [origins])]
            if stored and stored not in listed and expected not in listed:
                findings.append(
                    f"expected_origin {quote_untrusted(expected)} is not in targetOrigins. "
                    "A mismatch causes a browser mount failure."
                )
    if not (data.get("allowedPaymentTypes") or claims.get("allowedPaymentTypes")):
        findings.append("No `allowedPaymentTypes` in the decoded context.")
    integrity = (
        data.get("clientLibraryIntegrity")
        or claims.get("clientLibraryIntegrity")
        or data.get("clientLibrary")
    )
    if not integrity:
        findings.append(
            "No `clientLibraryIntegrity`. Load the library URL and integrity from the capture context. "
            "Do not hard-code those values."
        )
    lines = [
        "# Unified Checkout capture-context check",
        "",
        "- Decoded non-secret claims only. This tool does not send a payment.",
        "",
    ]
    if findings:
        lines.append("## Findings")
        lines.append("")
        lines.extend(f"- {item}" for item in findings)
    else:
        lines.append("No capture-context findings for session_400 or browser mount on these claims.")
    return "\n".join(lines) + "\n"


def map_anet_response_code(
    code: str = "",
    avs: str = "",
    cvv: str = "",
    echeck_code: str = "",
) -> str:
    """Map Authorize.Net response, AVS, CVV, and eCheck codes to VAS SMB fields."""
    catalog = load_guidance_catalog().get("anet_response_map") or {}
    lines = [
        "# Authorize.Net response-code map",
        "",
        "- Guidance only. This tool does not send a payment.",
        "- There is no 1:1 numeric map for every Authorize.Net reason code.",
        "",
    ]
    asked = False
    code_key = str(code or "").strip()
    if code_key:
        asked = True
        row = (catalog.get("response_code") or {}).get(code_key)
        if row:
            lines.append(f"- responseCode {quote_untrusted(code_key)}: {row}")
        else:
            lines.append(
                f"- responseCode {quote_untrusted(code_key)} is not in the bundled map. "
                "Use `get_response_code_guide` for VAS status and reason text."
            )
    avs_key = str(avs or "").strip().upper()
    if avs_key:
        asked = True
        row = (catalog.get("avs") or {}).get(avs_key)
        lines.append(
            f"- AVS {quote_untrusted(avs_key)} maps to `processorInformation.avs.code`"
            + (f": {row}" if row else ". The bundled map has no extra note for this letter.")
        )
    cvv_key = str(cvv or "").strip().upper()
    if cvv_key:
        asked = True
        row = (catalog.get("cvv") or {}).get(cvv_key)
        lines.append(
            f"- CVV {quote_untrusted(cvv_key)} maps to `processorInformation.cardVerification.resultCode`"
            + (f": {row}" if row else ".")
        )
    echeck_key = str(echeck_code or "").strip().upper()
    if echeck_key:
        asked = True
        row = (catalog.get("echeck") or {}).get(echeck_key)
        lines.append(
            f"- eCheck {quote_untrusted(echeck_key)}"
            + (f": {row}" if row else " is not in the bundled eCheck map.")
        )
    if not asked:
        lines.append("Pass `code`, `avs`, `cvv`, or `echeck_code`. The bundled tables stay in the catalog.")
        lines.append("")
        lines.append("responseCode 1 → AUTHORIZED. 2 → DECLINED. 3 → INVALID_REQUEST. 4 → PENDING_REVIEW.")
    return "\n".join(lines) + "\n"

"""Shared JWT, answer, and data-transfer constants.

Guidance only. This module does not send a payment or invent merchant values.
"""

from __future__ import annotations

from anet_vas_smb_mcp.utils.triage import http_signature_answer_lines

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


YES_ANSWERS = {"yes", "y", "true", "partner", "isv", "technology partner", "tech partner"}


NO_ANSWERS = {"no", "n", "false", "not a partner", "merchant"}


def http_signature_refusal() -> str:
    return (
        "# Authentication\n\n"
        "This guide uses JWT only. "
        "Ask which JWT form to use.\n\n"
        "JWT forms: P12 certificate, shared secret key pair, and REST Client SDK. "
        "No one form is assumed. `shared_secret` is a JWT form.\n\n"
        + "\n".join(http_signature_answer_lines())
    )


def is_http_signature(value: str) -> bool:
    return value.strip().lower() in HTTP_SIGNATURE_KEYS


JWT_AUTH_ALIASES = frozenset(
    {
        "jwt",
        "p12",
        "certificate",
        "shared_secret",
        "shared secret",
        "rest_sdk",
        "rest client sdk",
        "sdk",
        "both",
        "overview",
        "all",
        "",
    }
)

PATH_MODE_ALIASES = {
    "modify": "modify_existing",
    "existing": "modify_existing",
    "migrate": "modify_existing",
    "modify_existing": "modify_existing",
    "new": "build_new",
    "greenfield": "build_new",
    "build": "build_new",
    "build_new": "build_new",
}

FORM_ALIASES = {
    "p12": "p12",
    "certificate": "p12",
    "p12 certificate": "p12",
    "shared_secret": "shared_secret",
    "shared secret": "shared_secret",
    "shared_secret_key_pair": "shared_secret",
    "rest_sdk": "rest_sdk",
    "rest client sdk": "rest_sdk",
    "sdk": "rest_sdk",
}


def detect_jwt_form(blob: str) -> str:
    """Return one form only when the excerpts show exactly one form."""
    text = (blob or "").lower()
    found: list[str] = []
    if any(
        needle in text
        for needle in (
            "rest client sdk",
            "rest_sdk",
            "cybersource-rest-client",
            "cybersource_rest_client",
            "cybersource.rest.client",
        )
    ):
        found.append("rest_sdk")
    if any(needle in text for needle in (".p12", "vas_smb_p12", "p12 certificate", "pkcs12")):
        found.append("p12")
    if any(
        needle in text
        for needle in ("vas_smb_secret_key", "shared secret", "shared_secret", "merchant_secretkey", "merchantsecretkey")
    ):
        found.append("shared_secret")
    unique = list(dict.fromkeys(found))
    if len(unique) == 1:
        return unique[0]
    return ""


def normalize_jwt_form(value: str) -> str:
    """Return p12, shared_secret, rest_sdk, or empty when unanswered."""
    key = (value or "").strip().lower()
    if key in {"", "jwt", "overview", "all"}:
        return ""
    return FORM_ALIASES.get(key, "")


def normalize_path_mode(value: str) -> str:
    key = (value or "").strip().lower() or "modify_existing"
    return PATH_MODE_ALIASES.get(key, "")


def normalize_environment(value: str) -> str | None:
    key = (value or "").strip().lower() or "sandbox"
    if key in {"sandbox", "cas", "test"}:
        return "sandbox"
    if key in {"production", "live", "prod"}:
        return "production"
    return None

"""HTTP Signature is out of this guide. Kept so old imports do not teach it."""

from __future__ import annotations

OUT_OF_GUIDE = (
    "HTTP Signature is out of this guide. Use JWT only: P12 certificate, "
    "shared secret key pair, or REST Client SDK. Do not teach v-c-date."
)


def describe_http_signature_plan() -> str:
    return f"### Authentication\n\n- {OUT_OF_GUIDE}\n"


def http_signature_code_change_suggestions(language: str = "python") -> str:
    lang = language.strip().lower() or "python"
    return (
        f"### Code-change suggestions — JWT ({lang})\n\n"
        f"- {OUT_OF_GUIDE}\n"
        "- Call `get_auth_guidance` with mode=`jwt` and `get_api_sample` with sample_id=`jwt_headers`.\n"
    )

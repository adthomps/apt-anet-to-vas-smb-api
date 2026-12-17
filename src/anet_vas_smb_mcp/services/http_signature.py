"""HTTP Signature helpers — structural only; no live signing with secrets in scaffold.

When live API mode is enabled, implement Digest + Signature headers per VAS SMB docs
using credentials from Settings. Do not log secret material.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SignaturePlan:
    """Describes which headers a client must build — values intentionally omitted."""

    algorithm: str = "HmacSHA256"
    required_headers: tuple[str, ...] = (
        "host",
        "v-c-date",
        "request-target",
        "digest",
        "v-c-merchant-id",
    )
    notes: str = (
        "Sign host + v-c-date + request-target + digest + v-c-merchant-id with HmacSHA256. "
        "The signed date header is `v-c-date` (RFC 1123 GMT). "
        "Never embed the secret in source or MCP responses."
    )


def describe_http_signature_plan() -> str:
    plan = SignaturePlan()
    headers = ", ".join(f"`{h}`" for h in plan.required_headers)
    return (
        f"### HTTP Signature plan\n\n"
        f"- Create a **REST – Shared Secret** key in Business Center → Settings → Integrations.\n"
        f"- Env: `VAS_SMB_MERCHANT_ID`, `VAS_SMB_API_KEY_ID`, `VAS_SMB_SECRET_KEY`.\n"
        f"- Algorithm: `{plan.algorithm}`\n"
        f"- Typical covered headers: {headers}\n"
        f"- {plan.notes}\n"
        f"- Clock skew: keep `v-c-date` within about 5 minutes of UTC (RFC 1123 GMT).\n"
        f"- Digest: `SHA-256=` + Base64(SHA-256(exact body bytes)). Omit Digest on GET.\n"
        f"- Decode the Base64 shared secret before HMAC. VAS host must be `apitest.visaacceptance.com` or `api.visaacceptance.com`. Do not sign VAS REST with an authorize.net host.\n"
        f"- Still supported for sandbox POC and dual-run; schedule JWT migration by September 2026.\n"
    )


def http_signature_code_change_suggestions(language: str = "python") -> str:
    lang = language.strip().lower()
    if lang in {"node", "nodejs", "javascript", "ts", "typescript"}:
        return """### Code-change suggestions — HTTP Signature (Node.js)

1. Swap ANET login/transaction key config for `VAS_SMB_MERCHANT_ID` / `VAS_SMB_API_KEY_ID` / `VAS_SMB_SECRET_KEY`.
2. Add `signRequest({ method, path, body, host, merchantId, keyId, secret })` that sets `v-c-date`, `Digest`, `host`, `v-c-merchant-id`, and `Signature`. The signature date header is `v-c-date`, matching the samples.
3. Route all gateway calls through one signed `fetch`/`axios` wrapper so auth is not copy-pasted.
4. Keep the secret only in server env / secret manager — never in browser bundles.
""".strip()

    return """### Code-change suggestions — HTTP Signature (Python)

1. Replace ANET `api_login_id` / `transaction_key` with shared-secret env vars (see `.env.example`).
2. Add `build_http_signature_headers(method, path, body)` using HMAC-SHA256 over `host`, `v-c-date`, `request-target`, `digest`, and `v-c-merchant-id`. The signature date header is `v-c-date`.
3. Centralize signing in one gateway client class used by payments, TMS, and reporting modules.
4. Unit-test header construction with fixture bodies (no real secrets in fixtures).
""".strip()

"""JWT / P12 auth guidance — structural only; no signing with secrets."""

from __future__ import annotations


def describe_jwt_plan() -> str:
    return """### JWT (certificate) plan

- Create a **REST – Certificate** key in Business Center → Settings → Integrations.
- Store the downloaded `.p12` outside the repo; set `VAS_SMB_P12_PATH` and `VAS_SMB_P12_PASSWORD`.
- Request auth uses a signed JWT (JWS) with claims such as `iat`, `exp`, `v-c-merchant-id`, and key id metadata — follow current VAS SMB / CyberSource REST JWT docs for exact headers.
- Prefer JWT for **new** integrations and for **MLE** readiness (HTTP Signature → JWT by September 2026).
- Never log the P12 password or export private key material into MCP responses or source control.
""".strip()


def jwt_code_change_suggestions(language: str = "python") -> str:
    lang = language.strip().lower()
    if lang in {"node", "nodejs", "javascript", "ts", "typescript"}:
        return """### Code-change suggestions — JWT (Node.js)

1. Replace ANET `API Login ID` / `Transaction Key` config with env:
   - `VAS_SMB_MERCHANT_ID`, `VAS_SMB_API_KEY_ID`, `VAS_SMB_P12_PATH`, `VAS_SMB_P12_PASSWORD`
2. Add a small `createAuthHeaders(method, path, body)` helper that builds the JWT Authorization header from the P12 (use official REST SDK if available).
3. Point base URL at sandbox first (`VAS_SMB_RUN_ENVIRONMENT=https://apitest.visaacceptance.com`), then swap host + keys for production.
4. Keep card data out of logs; prefer hosted capture (UC/Microform) when PCI scope must shrink.
""".strip()

    return """### Code-change suggestions — JWT (Python)

1. Replace ANET `api_login_id` / `transaction_key` settings with:
   - `VAS_SMB_MERCHANT_ID`, `VAS_SMB_API_KEY_ID`, `VAS_SMB_P12_PATH`, `VAS_SMB_P12_PASSWORD`
2. Introduce `build_jwt_headers(method, resource, body)` (or official REST client) instead of XML SOAP headers.
3. Dual-configure hosts via `VAS_SMB_RUN_ENVIRONMENT` (sandbox/CAS vs production) — never reuse production P12 in sandbox.
4. For partners, ensure JWT merchant claims target the **transacting MID** and attach `clientReferenceInformation.partner.solutionId`.
""".strip()

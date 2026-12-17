"""JWT / P12 auth guidance — structural only; no signing with secrets."""

from __future__ import annotations


def describe_jwt_plan() -> str:
    return """### JWT (certificate) plan

- Create a **REST – Certificate** key in Business Center → Settings → Integrations.
- Store the downloaded `.p12` outside the repo; set `VAS_SMB_P12_PATH` and `VAS_SMB_P12_PASSWORD`.
- Send `Authorization: Bearer <JWS>` plus `host` and `Content-Type: application/json`.
- JWT header: `alg` (RS256 default), `kid` (P12 key id), `typ=JWT`.
- Current claims: `iat`, `exp` (at most ~120 seconds after iat), `iss` (merchant id that created the P12), `jti` (UUIDv4), `digest` + `digestAlgorithm` for bodies, `request-host`, `v-c-merchant-id`.
- Digest is Base64(SHA-256(exact body)); omit on empty GET/DELETE.
- Clock skew: keep iat/exp current (NTP). Expired or overly long tokens return 401.
- Older SDKs may still emit RFC1123 `iat` plus `x5c`; stricter JWT construction published February 2026 should be complete by March 2027. Prefer the official REST SDK.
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
3. Point the VAS base URL at CAS first (`VAS_SMB_RUN_ENVIRONMENT=https://apitest.visaacceptance.com`), then swap host + keys for VAS production `https://api.visaacceptance.com`. Do not use an Authorize.Net host for VAS JWT calls.
4. Keep card data out of logs; prefer hosted capture (UC/Microform) when PCI scope must shrink.
""".strip()

    return """### Code-change suggestions — JWT (Python)

1. Replace ANET `api_login_id` / `transaction_key` settings with:
   - `VAS_SMB_MERCHANT_ID`, `VAS_SMB_API_KEY_ID`, `VAS_SMB_P12_PATH`, `VAS_SMB_P12_PASSWORD`
2. Introduce `build_jwt_headers(method, resource, body)` (or official REST client) instead of XML SOAP headers.
3. Dual-configure hosts via `VAS_SMB_RUN_ENVIRONMENT` (sandbox/CAS vs production) — never reuse production P12 in sandbox.
4. For partners, ensure JWT merchant claims target the **transacting MID** and attach `clientReferenceInformation.partner.solutionId`.
""".strip()

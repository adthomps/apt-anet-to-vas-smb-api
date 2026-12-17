"""JWT auth guidance — structural only; no signing with secrets."""

from __future__ import annotations


def describe_jwt_plan() -> str:
    return """### JWT plan

- This guide uses JWT only. Three forms stay available: P12 certificate, shared secret key pair, and REST Client SDK. No one form is the only default.
- HTTP Signature is out of this guide. Do not offer it, and do not teach `v-c-date`.
- OAuth is excluded for now.
- Create JWT keys for the VAS SMB account. Do not send SMB users to Business Center URLs.
- Sandbox portal: `https://cte.acceptance.visa.com/`. Production portal: `https://acceptance.visa.com/`.
- Store a P12 outside the repo when using the certificate form; set `VAS_SMB_P12_PATH` and `VAS_SMB_P12_PASSWORD`.
- Shared-secret JWT uses `VAS_SMB_SECRET_KEY`. That secret signs the JWT. It is not an HTTP Signature secret.
- Send `Authorization: Bearer <JWS>` plus `host` and `Content-Type: application/json`.
- JWT request headers do not include `signature`, `digest`, `v-c-date`, or `v-c-merchant-id`.
- P12 JWT header `alg` can be RS256. Shared-secret JWT uses HMAC.
- Claims: `iat` and `exp` are Unix seconds. `exp` cannot exceed two minutes after `iat`. Also include `iss`, `jti`, `digest` and `digestAlgorithm` for bodies, `request-host`, `request-method`, `request-resource-path`, `v-c-merchant-id`, and `v-c-jwt-version` `2`.
- Digest is Base64(SHA-256(exact body)); omit on empty GET/DELETE. Digest is a JWT claim, not an HTTP header.
- Finish the February 2026 JWT construction and MLE update by March 2027.
- Treat Optional request and response MLE as required. GET and DELETE request MLE stays N/A. Not Enabled stays Not Enabled.
- MLE request body shape is `encryptedRequest`. Response body shape is `encryptedResponse`. RSA is RSA-OAEP-256 only.
- The SJC public certificate encrypts the JSON. P12 or shared secret signs the JWT.
- Payment and Unified Checkout webhook events require a separate subscription certificate.
- Never log the P12 password, shared secret, or private key material.
""".strip()


def jwt_code_change_suggestions(language: str = "") -> str:
    lang = language.strip().lower()
    if not lang:
        return (
            "### Code-change suggestions — JWT\n\n"
            "Language is unanswered. Ask which language the coding start should use. "
            "Do not assume Python."
        )
    if lang in {"node", "nodejs", "javascript", "ts", "typescript"}:
        return """### Code-change suggestions — JWT (Node.js)

1. Replace ANET `API Login ID` / `Transaction Key` config with env:
   - `VAS_SMB_MERCHANT_ID`, `VAS_SMB_API_KEY_ID`
   - P12 form: `VAS_SMB_P12_PATH`, `VAS_SMB_P12_PASSWORD`
   - Shared secret key pair form: `VAS_SMB_SECRET_KEY`
   - REST Client SDK form: use the official client with the same env names
2. Add one `createAuthHeaders(method, path, body)` helper that builds the JWT Authorization header.
3. JWT claims include `request-method`, `request-resource-path`, and `v-c-jwt-version` `2`. `exp` is Unix seconds and cannot exceed two minutes after `iat`.
4. Point the VAS base URL at Sandbox first (`VAS_SMB_RUN_ENVIRONMENT=https://apitest.visaacceptance.com`), then swap host and keys for Production `https://api.visaacceptance.com`. Do not use an Authorize.Net host for VAS JWT calls.
5. Keep card data out of logs. Prefer Unified Checkout when the current integration is hosted capture.
6. For endpoints marked Optional in the official MLE table, encrypt the request and decrypt the response. Name the shapes `encryptedRequest` and `encryptedResponse`. Do not copy crypto samples from this MCP.
""".strip()

    return """### Code-change suggestions — JWT (Python)

1. Replace ANET `api_login_id` / `transaction_key` settings with:
   - `VAS_SMB_MERCHANT_ID`, `VAS_SMB_API_KEY_ID`
   - P12 form: `VAS_SMB_P12_PATH`, `VAS_SMB_P12_PASSWORD`
   - Shared secret key pair form: `VAS_SMB_SECRET_KEY`
   - REST Client SDK form: use the official client with the same env names
2. Introduce `build_jwt_headers(method, resource, body)` or the official REST client instead of XML SOAP headers.
3. JWT claims include `request-method`, `request-resource-path`, and `v-c-jwt-version` `2`. JWT requests use Authorization Bearer. Digest is a JWT claim.
4. Configure hosts via `VAS_SMB_RUN_ENVIRONMENT` (Sandbox vs Production). Never reuse Production keys in Sandbox.
5. For partners, ensure JWT merchant claims target the **transacting MID** and attach `clientReferenceInformation.partner.solutionId`.
6. Treat Optional MLE endpoints as required. Request encryption uses the SJC public certificate. Webhook MLE uses a separate subscription certificate.
""".strip()

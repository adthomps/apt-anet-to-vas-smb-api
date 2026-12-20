# AIM → custom REST Sandbox spot-check

Guidance walkthrough for a Sandbox check of the locked AIM path. This folder is a test fixture for AIM → Direct custom API REST. The example directory name still includes `cas` because the script path is unchanged. Call the environment Sandbox. Inventory of this folder names product `AIM` and destination `rest_api`.

- Locked mapping: **AIM, ANET API (XML or JSON) → Direct custom API REST**. SOAP is for ARB and CIM.
- Environment: **VAS Sandbox only**
- VAS Sandbox host: `https://apitest.visaacceptance.com`
- JWT request host: `apitest.visaacceptance.com`
- Authorize.Net Sandbox XML host (the integration being replaced): `https://apitest.authorize.net/xml/v1/request.api`
- Do not treat `apitest` as belonging to only one system.
- Authentication is JWT only: P12 certificate, shared secret key pair, or REST Client SDK.
- This example does **not** send a live request. The gate script refuses a POST until a later live send is authorized.

Do not mix another host into this walkthrough. There is no dual run.

## 1. Retire the AIM pieces

Stop sending AIM name-value posts and the credential/hash bundle:

| Retire | Why |
|--------|-----|
| AIM form POST / `createTransactionRequest` XML or JSON | VAS Payments is JSON REST, not an AIM envelope |
| `x_login` / API Login ID | No Authorize.Net credential carries over |
| `x_tran_key` / Transaction Key | Replaced by JWT keys |
| `x_fp_hash`, `x_fp_sequence`, `x_fp_timestamp` and other AIM fingerprints | REST auth is JWT, not an ANET hash |
| `merchantAuthentication` inside the body | Credentials move to the JWT |
| Numeric `responseCode` 1/2/3/4 and `transId` as the only follow-up id | Use VAS `id` + `status`. Testing outcomes follow the response-code page. Payment decline status is `DECLINED`. |

The retired AIM shape is in `retired-aim-request.json`. Those ANET login/key/hash values stay placeholders. Do not paste real ANET keys into the repo.

## 2. REST payment endpoint

Sale (the AIM `AUTH_CAPTURE` equivalent):

```http
POST https://apitest.visaacceptance.com/pts/v2/payments
```

Body: `request.payment.json`

- `processingInformation.capture: true` = sale
- Amounts are strings
- `clientReferenceInformation.code` is a correlation id, not a duplicate-charge lock
- Card fields stay as `<CARD_NUMBER>` and the other card placeholders until they are replaced in a **local** copy

This MCP does not POST that URL.

## 3. JWT

Headers and claims: `headers.jwt.json`

JWT request headers:

- `content-type`: `application/json`
- `host`: `apitest.visaacceptance.com`
- `authorization`: `Bearer <JWS_FROM_P12>`

JWT requests send `Authorization: Bearer`. Do not send `signature`, `digest`, `v-c-date`, or `v-c-merchant-id` as HTTP headers.

JWT claims include:

- `iat` and `exp` as Unix seconds. `exp` cannot exceed two minutes after `iat`.
- `iss`, `jti`, `digest`, `digestAlgorithm`
- `request-host` (`apitest.visaacceptance.com`)
- `request-method` (`post`)
- `request-resource-path` (`/pts/v2/payments`)
- `v-c-merchant-id`
- `v-c-jwt-version` (`2`)

Forms:

- P12 certificate: `<VAS_SMB_P12_PATH>`, `<VAS_SMB_P12_PASSWORD>`, JWT `kid` = `<P12_KEY_ID>`
- Shared secret key pair: `<VAS_SMB_SECRET_KEY>` signs the JWT
- REST Client SDK

Treat Optional request and response MLE as required. Name `encryptedRequest` and `encryptedResponse`. RSA is RSA-OAEP-256 only. This example does not include crypto samples.

## 4. Sample responses

- Success shape: `response.success.json` (`status: AUTHORIZED`)
- Decline shape: `response.declined.json` (`status: DECLINED`)

Both are placeholders. A later happy-path spot-check passes only on a sale that returns HTTP 201 (or 200) with `status` `AUTHORIZED` and a VAS payment `id`. `DECLINED`, HTTP 401, or a missing `id` is a fail. Follow https://developer.visaacceptance.com/api/reference/response-codes.html.

## 5. Placeholders to replace

Replace these in an **uncommitted** copy. Do not commit the replacements.

| Placeholder | Replace with |
|-------------|--------------|
| `<VAS_SMB_MERCHANT_ID>` | Sandbox merchant id |
| `<VAS_SMB_API_KEY_ID>` | Sandbox REST Key ID |
| `<VAS_SMB_SECRET_KEY>` | Sandbox shared secret key pair value for JWT |
| `<VAS_SMB_P12_PATH>` | Local path to the Sandbox P12 |
| `<VAS_SMB_P12_PASSWORD>` | Sandbox P12 password |
| `<P12_KEY_ID>` | P12 key id used as JWT `kid` |
| `<JWS_FROM_P12>` | JWT signed locally |
| `<CARD_NUMBER>` | A card value chosen for the Sandbox test |
| `<CARD_EXPIRATION_MONTH>` | Card expiration month |
| `<CARD_EXPIRATION_YEAR>` | Card expiration year |
| `<CARD_SECURITY_CODE>` | Card security code |

Signing values filled locally after the body and credentials exist:

- `<DIGEST_SHA256_BASE64>`
- `<JWT_IAT_UNIX>`
- `<JWT_EXP_UNIX>`
- `<JWT_JTI_UUID>`

The committed files keep every token above. Prefer the card placeholders. Do not treat any card number in this repo as a live card.

## 6. Gate command (no live POST)

From the repo root:

```powershell
.\.venv\Scripts\python.exe scripts\spot_check_aim_cas.py
```

Expected while placeholders remain (committed example):

- Exit code `1`
- Output names each placeholder still present
- Output states that no live request was sent

After placeholders and local signing values are replaced in a working copy:

```powershell
.\.venv\Scripts\python.exe scripts\spot_check_aim_cas.py --dir path\to\local-copy
```

The script still does **not** POST. `--send` / `--live` exit non-zero and say live send is disabled.

## 7. Pass / fail checks for a later Sandbox sale

Use these only after the gate is clean **and** a live Sandbox POST is later authorized.

| Check | Pass | Fail |
|-------|------|------|
| Host | URL and `host` / `request-host` are Sandbox only | Any other API host |
| Auth | JWT Bearer is present; claims include request-method, request-resource-path, and v-c-jwt-version 2 | Missing digest claim on POST; secret in the JSON body; HTTP Signature headers |
| Request | `POST /pts/v2/payments` with capture true and placeholder-replaced card fields | AIM `x_login` / `x_tran_key` / hash still sent |
| Response | HTTP 201/200, `status` `AUTHORIZED`, VAS `id` present | 401, `DECLINED`, missing `id`, ANET `responseCode` treated as success |
| Secrets | Keys stay in local env / P12 | Secret, P12 password, or JWS committed or logged |

## Files

| File | Role |
|------|------|
| `placeholders.json` | Canonical placeholder list |
| `retired-aim-request.json` | AIM fields that go away |
| `request.payment.json` | Sandbox Payments sale body |
| `headers.jwt.json` | JWT header/claim sketch |
| `response.success.json` | Pass response shape |
| `response.declined.json` | Fail response shape |
| `../../scripts/spot_check_aim_cas.py` | Placeholder/Sandbox gate; no live send |

# AIM → custom REST CAS spot-check

Guidance walkthrough for Adam’s sandbox/CAS check of the locked AIM path.

- Locked mapping: **AIM, ANET API (XML/JSON/SOAP) → Direct custom API REST**
- Environment: **VAS sandbox/CAS only**
- VAS CAS host: `https://apitest.visaacceptance.com`
- HTTP Signature host header: `apitest.visaacceptance.com`
- Authorize.Net sandbox XML host (retired dual-run side): `https://apitest.authorize.net/xml/v1/request.api`
- Do not treat `apitest` as belonging to only one system.
- This example does **not** send a live request. The gate script refuses a POST until Adam later says to send one.

Do not mix another host into this walkthrough.

## 1. Retire the AIM pieces

Stop sending AIM name-value posts and the credential/hash bundle:

| Retire | Why |
|--------|-----|
| AIM form POST / `createTransactionRequest` XML or JSON | VAS Payments is JSON REST, not an AIM envelope |
| `x_login` / API Login ID | Replaced by merchant id on headers |
| `x_tran_key` / Transaction Key | Replaced by REST Key ID + shared secret or P12 |
| `x_fp_hash`, `x_fp_sequence`, `x_fp_timestamp` and other AIM fingerprints | REST auth is HTTP Signature or JWT, not an ANET hash |
| `merchantAuthentication` inside the body | Credentials move to headers |
| Numeric `responseCode` 1/2/3/4 and `transId` as the only follow-up id | Use VAS `id` + `status` (`AUTHORIZED`, `DECLINED`, `PENDING`) |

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
- Card fields stay as `<CARD_NUMBER>` and the other card placeholders until Adam replaces them in a **local** copy

This MCP does not POST that URL.

## 3. HTTP Signature (CAS POC)

Headers: `headers.http-signature.json`

Required POST headers:

- `host`: `apitest.visaacceptance.com`
- `v-c-date`: RFC 1123 GMT — **this is the signature date header**
- `digest`: `SHA-256=` + Base64(SHA-256(exact body bytes))
- `v-c-merchant-id`: `<VAS_SMB_MERCHANT_ID>`
- `signature`: `keyid="<VAS_SMB_API_KEY_ID>", algorithm="HmacSHA256", headers="host v-c-date request-target digest v-c-merchant-id", signature="<HTTP_SIGNATURE_HMAC>"`

Signed string order: `host v-c-date request-target digest v-c-merchant-id`  
`request-target` for this sale: `post /pts/v2/payments`

Decode the Base64 shared secret `<VAS_SMB_SECRET_KEY>` before HMAC. Keep `v-c-date` within about 5 minutes of UTC.

## 4. JWT alternative

Headers and claims: `headers.jwt.json`

- `Authorization: Bearer <JWS_FROM_P12>`
- JWT `kid` = `<P12_KEY_ID>`
- P12 path/password placeholders: `<VAS_SMB_P12_PATH>`, `<VAS_SMB_P12_PASSWORD>`
- Claims include `iat`, `exp`, `iss`, `jti`, `digest`, `digestAlgorithm`, `request-host` (`apitest.visaacceptance.com`), `v-c-merchant-id`

Pick HTTP Signature **or** JWT for a given request. Do not send both.

## 5. Sample responses

- Success shape: `response.success.json` (`status: AUTHORIZED`)
- Decline shape: `response.declined.json` (`status: DECLINED`)

Both are placeholders. This happy-path spot-check passes only on a sale that returns HTTP 201 (or 200) with `status` `AUTHORIZED` and a VAS payment `id`. `DECLINED`, HTTP 401, or a missing `id` is a fail.

## 6. Placeholders Adam must replace

Replace these in a **local** copy. Do not commit the replacements.

| Placeholder | Replace with |
|-------------|--------------|
| `<VAS_SMB_MERCHANT_ID>` | CAS merchant id |
| `<VAS_SMB_API_KEY_ID>` | CAS REST Key ID |
| `<VAS_SMB_SECRET_KEY>` | CAS HTTP Signature shared secret |
| `<VAS_SMB_P12_PATH>` | Local path to the CAS P12 |
| `<VAS_SMB_P12_PASSWORD>` | CAS P12 password |
| `<P12_KEY_ID>` | P12 key id used as JWT `kid` |
| `<JWS_FROM_P12>` | JWT signed locally from that P12 |
| `<CARD_NUMBER>` | A card value Adam chooses for the CAS test |
| `<CARD_EXPIRATION_MONTH>` | Card expiration month |
| `<CARD_EXPIRATION_YEAR>` | Card expiration year |
| `<CARD_SECURITY_CODE>` | Card security code |

Signing values filled locally after the body and credentials exist:

- `<V_C_DATE_RFC1123_GMT>`
- `<DIGEST_SHA256_BASE64>`
- `<HTTP_SIGNATURE_HMAC>`
- `<JWT_IAT_UNIX>`
- `<JWT_EXP_UNIX>`
- `<JWT_JTI_UUID>`

The committed files keep every token above. Prefer the card placeholders. Do not treat any card number in this repo as a live card.

## 7. Gate command (no live POST)

From the repo root:

```powershell
.\.venv\Scripts\python.exe scripts\spot_check_aim_cas.py
```

Expected while placeholders remain (committed example):

- Exit code `1`
- Output names each placeholder still present
- Output states that no live request was sent

After Adam replaces placeholders and local signing values in a working copy:

```powershell
.\.venv\Scripts\python.exe scripts\spot_check_aim_cas.py --dir path\to\local-copy
```

The script still does **not** POST. `--send` / `--live` exit non-zero and say live send is disabled until Adam later asks for it.

## 8. Pass / fail checks for a later CAS sale

Use these only after the gate is clean **and** Adam later authorizes a live CAS POST.

| Check | Pass | Fail |
|-------|------|------|
| Host | URL and `host` / `request-host` are CAS only | Any other API host |
| Auth | HTTP Signature uses `v-c-date`, or JWT Bearer is present | Signature date header is not `v-c-date`; missing digest on POST; secret in the JSON body |
| Request | `POST /pts/v2/payments` with capture true and placeholder-replaced card fields | AIM `x_login` / `x_tran_key` / hash still sent |
| Response | HTTP 201/200, `status` `AUTHORIZED`, VAS `id` present | 401, `DECLINED`, missing `id`, ANET `responseCode` treated as success |
| Secrets | Keys stay in local env / P12 | Secret, P12 password, or JWS committed or logged |

## Files

| File | Role |
|------|------|
| `placeholders.json` | Canonical placeholder list |
| `retired-aim-request.json` | AIM fields that go away |
| `request.payment.json` | CAS Payments sale body |
| `headers.http-signature.json` | HTTP Signature header sketch |
| `headers.jwt.json` | JWT header/claim sketch |
| `response.success.json` | Pass response shape |
| `response.declined.json` | Fail response shape |
| `../../scripts/spot_check_aim_cas.py` | Placeholder/CAS gate; no live send |

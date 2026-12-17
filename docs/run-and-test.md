# Run and test `anet-vas-smb-mcp`

Practical Windows steps for Adam. This MCP is guidance only: it drafts maps, flows, samples, and code-change notes. It does not send charges.

PRs #1–#3 are merged on `main`. Install packaging and a public release stay last. Do not publish a package or create a GitHub release from this guide.

## 1. Prerequisites (Windows)

You need:

- Windows with PowerShell
- Python **3.10 or newer** (`python --version`)
- This checkout at the repo root:

```text
C:\Users\sanch\Documents\Github-New\APT ANET to VAS SMB MCP API
```

Open **that folder** in Cursor (`File → Open Folder…`). Do not open a parent folder. The project MCP config is `.cursor\mcp.json` in the repo root.

Guidance tools need no credentials. Copy `.env.example` only when you later want env names documented. Do not commit real secrets.

## 2. Install the editable venv

From the repo root:

```powershell
cd "C:\Users\sanch\Documents\Github-New\APT ANET to VAS SMB MCP API"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e .
.\.venv\Scripts\python.exe -m anet_vas_smb_mcp.server --help
```

Pass: `--help` prints `anet-vas-smb-mcp — ANET → VAS SMB guidance/blueprint MCP`.

If `.venv` already exists, skip `python -m venv .venv` and reinstall with:

```powershell
.\.venv\Scripts\python.exe -m pip install -e .
```

## 3. Wire Cursor MCP

1. Confirm the venv from step 2 exists. Project config starts the server with  
   `${workspaceFolder}/.venv/Scripts/python.exe -m anet_vas_smb_mcp.server start`.
2. In Cursor: **Customize → MCPs** (search **MCP**, not `mpc`).
3. Find **`anet-vas-smb-mcp`** and turn it **On**.
4. After a pull, catalog change, or venv reinstall: toggle the server off/on, or fully quit Cursor (including the tray) and reopen this folder so the process reloads.
5. If the server is missing or red: **Ctrl+Shift+U** → Output → **MCP Logs**.

More click-path detail: `docs/cursor-mcp-windows.md`.

User-level config on this Surface may also live at `%USERPROFILE%\.cursor\mcp.json`. Project config is enough when this folder is the workspace.

## 4. Smoke in Cursor

In Agent chat, ask Cursor to call these tools. Credentials are not required.

### Map SIM

Call `map_anet_concept` with `SIM`.

Pass:

- Locked destination includes **Unified Checkout** and **Flex**
- Depth sections appear (when to pick, retired ANET pieces, replacements, auth, sandbox/CAS vs production)
- `get_field_map` is listed as a next call

Fail: destination is Simple Checkout / Pay by Link, or the locked SIM/DPM path is missing.

### Field map

Call `get_field_map` with `SIM`.

Pass: table includes `x_tran_key` and Unified Checkout / Flex replacements.

Fail: `No field map for SIM`.

### CAS AIM flow

Call `get_integration_flow` with flow `aim` and environment `sandbox` (or `cas`).

Pass:

- VAS CAS host is `https://apitest.visaacceptance.com`
- Body includes `/pts/v2/payments`
- Step text does **not** tell you to use the VAS production API host
- Flow text does **not** point this VAS call at an Authorize.Net host

Fail: VAS production host appears in this sandbox/CAS flow, an Authorize.Net XML host is used as the VAS destination, or the AIM custom REST path is missing.

### Hosts (ANET and VAS stay separate)

Call `get_environment_guide` with `overview`.

| System | Environment | Host |
|--------|-------------|------|
| Authorize.Net XML | production | `https://api.authorize.net/xml/v1/request.api` |
| Authorize.Net XML | sandbox | `https://apitest.authorize.net/xml/v1/request.api` |
| VAS SMB REST | CAS / sandbox | `https://apitest.visaacceptance.com` |
| VAS SMB REST | production | `https://api.visaacceptance.com` |

`apitest` is a shared hostname prefix. Call `get_environment_guide` with `apitest` and confirm it returns **both** `https://apitest.authorize.net/xml/v1/request.api` and `https://apitest.visaacceptance.com`.

Pass: ANET guidance names only Authorize.Net XML hosts. VAS guidance names only visaacceptance.com hosts.

Fail: an ANET host is a `visaacceptance.com` or CyberSource URL, or a VAS host is an `authorize.net` URL.

Optional extra Cursor checks: `map_anet_concept` `AIM`, `get_field_map` `AIM`, `get_auth_guidance` `both` (must mention `v-c-date`).

## 5. Local tests

These commands do not use the network and do not need secrets.

```powershell
cd "C:\Users\sanch\Documents\Github-New\APT ANET to VAS SMB MCP API"
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe scripts\smoke_mcp_tools.py
```

Expected on current `main`:

| Command | Pass | Fail |
|---------|------|------|
| unittest | **22/22 OK**, exit 0 | any `FAIL` / non-zero exit |
| smoke | **74 PASS / 0 FAIL**, exit 0 | any `[FAIL]` line or non-zero exit |

## 6. AIM CAS example

Walkthrough: `examples/aim-cas-spot-check/README.md`  
Host for this VAS example: `https://apitest.visaacceptance.com` only. Authorize.Net sandbox XML stays on `https://apitest.authorize.net/xml/v1/request.api` and is not the VAS CAS host.

This is a CAS sale sketch for AIM → `POST /pts/v2/payments`. Do **not** send a live request unless you later say to.

### Placeholders you must replace (local copy only)

Replace these in a **local** copy. Do not commit the replacements.

- `<VAS_SMB_MERCHANT_ID>` — CAS merchant id
- `<VAS_SMB_API_KEY_ID>` — CAS REST Key ID
- `<VAS_SMB_SECRET_KEY>` — CAS HTTP Signature shared secret
- `<VAS_SMB_P12_PATH>` — local CAS P12 path
- `<VAS_SMB_P12_PASSWORD>` — CAS P12 password
- `<P12_KEY_ID>` — JWT `kid`
- `<JWS_FROM_P12>` — JWT signed locally from that P12
- `<CARD_NUMBER>`
- `<CARD_EXPIRATION_MONTH>`
- `<CARD_EXPIRATION_YEAR>`
- `<CARD_SECURITY_CODE>`

Then fill local signing values:

- `<V_C_DATE_RFC1123_GMT>`
- `<DIGEST_SHA256_BASE64>`
- `<HTTP_SIGNATURE_HMAC>`
- `<JWT_IAT_UNIX>`
- `<JWT_EXP_UNIX>`
- `<JWT_JTI_UUID>`

Use HTTP Signature **or** JWT for a given request. HTTP Signature date header is `v-c-date`.

### ANET login and key stay retired

ANET API Login ID and Transaction Key are **not** on the provide list for the VAS CAS call.

They remain retired placeholders in `examples/aim-cas-spot-check/retired-aim-request.json`:

- `x_login` = `<ANET_API_LOGIN_ID>`
- `x_tran_key` = `<ANET_TRANSACTION_KEY>`

Do not paste real ANET keys into the repo. Do not send `x_login` / `x_tran_key` / AIM hashes to VAS. VAS replacements are merchant id plus REST Key ID and shared secret, or P12/JWT.

### Spot-check script

Committed example (placeholders still present):

```powershell
.\.venv\Scripts\python.exe scripts\spot_check_aim_cas.py
```

Expected now: exit **1**, output lists each leftover placeholder, and **No live request was sent.**

After you replace placeholders in a local copy:

```powershell
.\.venv\Scripts\python.exe scripts\spot_check_aim_cas.py --dir path\to\local-copy
```

Pass: exit 0, `PASS:`, and still **No live request was sent.**

`--send` / `--live` exit non-zero and refuse a POST.

## 7. Expected pass / fail

| Check | Pass | Fail |
|-------|------|------|
| Venv help | `--help` prints the MCP usage banner | import error or missing `.venv` |
| Cursor MCP | `anet-vas-smb-mcp` listed and On; tools callable | missing server, red status, or tools absent after reload |
| Cursor SIM map | UC or Flex locked path | wrong product or empty mapping |
| Cursor SIM field map | `x_tran_key` present | no field map |
| Cursor CAS AIM flow | VAS CAS host + `/pts/v2/payments` | VAS production host or an Authorize.Net host in sandbox/CAS flow text |
| Cursor environment guide | four hosts: ANET production/sandbox and VAS CAS/production | ANET host on visaacceptance.com, or VAS host on authorize.net |
| Cursor `apitest` alias | both ANET sandbox and VAS CAS hosts | alias treated as belonging to only one system |
| unittest | 22/22 OK | any failing test |
| smoke | 74/74 PASS | any FAIL |
| CAS gate on committed example | exit 1, placeholders listed, no POST | exit 0 while placeholders remain, or any network send |
| CAS gate on filled local copy | exit 0, no POST | leftover placeholders, or production host in the copy |
| Live CAS payment | not part of this guide | any POST unless you later authorize it |

## 8. What is not published yet

Still unpublished / not done:

- PyPI / pipx / uvx package
- GitHub Release or installer
- Live charge, invoice, or Pay by Link execution in this MCP (`@visaacceptance/mcp` owns live invoice/link tools)
- Live CAS POST from `scripts/spot_check_aim_cas.py`
- Review items 6–8 (deadline wording, workflow-order unification, credential-helper defaults)

Local editable install + Cursor `mcp.json` is the supported run path until packaging is explicitly requested.

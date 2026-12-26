# Run and test `anet-vas-smb-mcp`

Practical Windows, Linux, and macOS steps. This MCP is guidance only: it drafts maps, flows, samples, and code-change notes. It makes no authenticated VAS call and does not send charges.

Sample demos live only at https://github.com/adthomps/anet-demo-samples. In-repo `examples/` folders are CI fixtures. They are not that demo set.

Install from a checkout or from the packaged command. See `docs/install.md`.

## 1. Prerequisites

You need:

- Windows with PowerShell, or Linux/macOS with a shell
- Python **3.10 or newer** (`python --version` or `python3 --version`)
- This checkout at the repository root.

Open **the repository root** in Cursor (`File → Open Folder…`). Do not open a parent folder. The project MCP config is `.cursor/mcp.json` in the repo root.

The same checkout can be tested in Claude Desktop, Claude Code, or GitHub Copilot in Visual Studio Code. Those client steps are in [`docs/client-test-windows.md`](client-test-windows.md). Use one client for a session.

Guidance tools need no credentials. Copy `.env.example` only when you later want env names documented. Do not commit real secrets. `get_code_template` and `suggest_code_changes` ask or refuse when language or JWT form is omitted — no silent Python default. When JWT form is `rest_sdk`, replies point at official Visa Acceptance / CyberSource REST Client SDK pages (language-aware when answered); this MCP does not download SDKs. Templates and samples use placeholders, not merchant values.

## 2. Install the editable venv

From the repository root.

Windows:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e .
.\.venv\Scripts\python.exe -m anet_vas_smb_mcp.server --help
```

Linux or macOS:

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
.venv/bin/python -m anet_vas_smb_mcp.server --help
```

Pass: `--help` prints `anet-vas-smb-mcp — ANET → VAS SMB guidance/blueprint MCP`.

If `.venv` already exists, skip the venv create step and reinstall with the venv Python `-m pip install -e .`.

## 3. Wire Cursor MCP

1. Confirm the venv from step 2 exists. Project config starts the server with the installed `anet-vas-smb-mcp` command, or with the checkout venv Python: Windows `${workspaceFolder}/.venv/Scripts/python.exe`, Linux/macOS `${workspaceFolder}/.venv/bin/python`, plus `-m anet_vas_smb_mcp.server start`. `.cursor/mcp.json.example` uses `anet-vas-smb-mcp`.
2. In Cursor: **Customize → MCPs** (search **MCP**, not `mpc`).
3. Find **`anet-vas-smb-mcp`** and turn it **On**.
4. After a pull, catalog change, or venv reinstall: toggle the server off/on, or fully quit Cursor (including the tray) and reopen this folder so the process reloads.
5. If the server is missing or red: **Ctrl+Shift+U** → Output → **MCP Logs**.

More click-path detail: `docs/cursor-mcp-windows.md`.

User-level config may also live at `%USERPROFILE%\.cursor\mcp.json`. Project config is enough when this folder is the workspace.

## 4. Smoke in Cursor

Leave one `anet-vas-smb-mcp` server connected. A user-level copy can answer while this checkout is current.

Load `skills/anet-to-vas-smb-move/SKILL.md` when the request is an Authorize.Net to VAS SMB move. After inventory names the product, open the matching destination reference. A connected client can also read MCP resources `skill://anet-to-vas-smb-move` and the destination-reference resources. Those resources return the same text as the files. Catalog facts stay in the tools.

Call `get_guidance_identity` first. Quote the auth paragraph. It must say JWT only and JWT only. `shared_secret` is a JWT form. If the paragraph mentions September 2026, or is not JWT only, stop and reload the MCP.

In Agent chat, ask Cursor to call these tools. Credentials are not required.

### Map SIM

Call `map_anet_concept` with `SIM`.

Pass:

- Locked destination is **Unified Checkout**. Flex only when Unified Checkout cannot do the job shown in the code
- Depth sections appear (when to pick, retired ANET pieces, replacements, JWT auth, Sandbox vs Production)
- `get_field_map` is listed as a next call

Fail: destination is Simple Checkout / Pay by Link, or the locked SIM/DPM path is missing.

### Field map

Call `get_field_map` with `SIM`.

Pass: table includes `x_tran_key` and Unified Checkout replacements.

Fail: `No field map for SIM`.

### Sandbox AIM flow

Call `get_integration_flow` with flow `aim` and environment `sandbox` (or `cas`).

Pass:

- VAS Sandbox host is `https://apitest.visaacceptance.com`
- Body includes `/pts/v2/payments`
- Step text does **not** tell you to use the VAS Production API host
- Flow text does **not** point this VAS call at an Authorize.Net host
- Environment label is Sandbox

Fail: VAS Production host appears in this Sandbox flow, an Authorize.Net XML host is used as the VAS destination, or the AIM custom REST path is missing.

### Hosts (ANET and VAS stay separate)

Call `get_environment_guide` with `overview`.

| System | Environment | Host |
|--------|-------------|------|
| Authorize.Net XML | production | `https://api.authorize.net/xml/v1/request.api` |
| Authorize.Net XML | sandbox | `https://apitest.authorize.net/xml/v1/request.api` |
| VAS SMB REST | Sandbox | `https://apitest.visaacceptance.com` |
| VAS SMB REST | Production | `https://api.visaacceptance.com` |
| VAS SMB portal | Sandbox | `https://cte.acceptance.visa.com/` |
| VAS SMB portal | Production | `https://acceptance.visa.com/` |

`apitest` is a shared hostname prefix. Call `get_environment_guide` with `apitest` and confirm it returns **both** `https://apitest.authorize.net/xml/v1/request.api` and `https://apitest.visaacceptance.com`.

Pass: ANET guidance names only Authorize.Net XML hosts. VAS guidance names only visaacceptance.com hosts.

Fail: an ANET host is a `visaacceptance.com` or CyberSource URL, or a VAS host is an `authorize.net` URL.

Optional extra Cursor checks:

- `map_anet_concept` `AIM`
- `get_field_map` `AIM`
- `get_auth_guidance` `jwt` (must keep the three JWT forms, ask which form to use, mention JWT claims `request-method`, `request-resource-path`, and `v-c-jwt-version`; must say JWT only; must not return REST Client SDK install help)
- `get_auth_guidance` `p12`, `shared_secret`, and `rest_sdk` (setup steps for that form; SMB portals; locked hosts; official SDK index/tutorial links on `rest_sdk`). `rest_sdk` with no language must ask for language and must not default to Python.
- `get_code_template` / `suggest_code_changes` with language but no JWT form must ask which form; with neither must ask language first.
- `get_environment_guide` with `topic=hosts` (Production and Sandbox hosts, the two VAS SMB portals, and Authorize.Net webhook management URLs)
- `get_response_code_guide` with status `DECLINED` (held-for-review labels stay separate and unpaired; reply points at the official Sandbox test-data and response-code pages and does not paste a test-card table)
- `get_catalog_endpoint` `uc_session` (must list this guide's required session fields, mark `allowedPaymentTypes` as required by this guide, omit `clientVersion` by default, include the official hubs, and keep unanswered merchant values as questions)
- `get_api_sample` `uc_session` (must include `allowedPaymentTypes` and an `https` origin, and must say `clientVersion` is omitted by default)

## 5. Tests, lint, and build

This repository does not use GitHub Actions. Nothing runs on a pull request, so run the checks here before you merge.

In Visual Studio Code, open the repository root and choose **Terminal > Run Task**:

| Task | What it runs |
|------|--------------|
| **Set up** | Creates `.venv` and installs the dev tools. Run it once, and again after dependencies change. On Windows, stop the MCP server in your client first if it runs from this `.venv`. |
| **Test** | Unit tests with coverage, smoke, and the offline eval |
| **Lint** | Skill mirrors, ruff, mypy, and pip-audit |
| **Build** (**Ctrl+Shift+B**) | Builds the wheel and sdist into `dist/`, installs the wheel in a clean venv, and tests it there |
| **All checks** | Test, Lint, and Build. Run this before merging. |

To check a pull request before merging it, check out its branch first. Each task ends with a pass or fail summary. The same steps work in a terminal: `python scripts/check.py setup`, then `check.py` with `test`, `lint`, `package`, or nothing for all three, using the `.venv` Python. Set up, Lint, and Build reach PyPI.

### Offline tests by hand

These commands do not use the network and do not need secrets. Run them from the repository root.

Windows:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe scripts\smoke_mcp_tools.py
.\.venv\Scripts\python.exe -m tests.eval.run --report eval.json --baseline tests/eval/baseline.json
```

Linux or macOS:

```bash
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python scripts/smoke_mcp_tools.py
.venv/bin/python -m tests.eval.run --report eval.json --baseline tests/eval/baseline.json
```

`tests/test_demo_detection_harness.py` scores gather/inventory (and related gates) against `tests/fixtures/demo_expectations/`. It uses in-repo examples and committed synthetics so CI does not fetch the sample-demo repository. Optional override: set `ANET_DEMO_SIM_HOST_PATH` to a checkout of https://github.com/adthomps/anet-demo-samples/tree/main/sim-sandbox-demo when scoring that sample. No folder named `ANET Demos` is assumed. In-repo `examples/` folders are not the sample-demo set. Green harness is a CI scorecard only — it does not finish the sample-demo ladder. Follow `docs/sample-demo-ladder-runbook.md` for the per-fixture stages 0–6 checklist. After the MCP ladder and tests look green, optional Sandbox payment spot-checks are listed in `docs/sandbox-payment-spot-check.md` (not automated).

Expected on this checkout:

| Command | Pass | Fail |
|---------|------|------|
| unittest | all tests OK, exit 0 (includes scored demo harness) | any `FAIL` / non-zero exit |
| smoke | every check PASS, exit 0 | any `[FAIL]` line or non-zero exit |
| eval | no rule violations and no baseline regressions, exit 0 | any violation, regression, or non-zero exit |

## 6. AIM Sandbox example

Walkthrough: `examples/aim-cas-spot-check/README.md`. That folder is an in-repo CI fixture. The catalog does not absorb it. The in-repo SIM Worker runbook stays in `examples/sim-unified-checkout-demo/RUNBOOK.md`. Those folders are not the sample-demo set at https://github.com/adthomps/anet-demo-samples. No folder named ANET Demos is assumed.
Host for this VAS example: `https://apitest.visaacceptance.com` only. Authorize.Net Sandbox XML stays on `https://apitest.authorize.net/xml/v1/request.api` and is not the VAS Sandbox host.

This is a Sandbox sale sketch for AIM → `POST /pts/v2/payments`. Do **not** send a live request unless you later say to.

### Placeholders you must replace (uncommitted copy only)

Replace these in an uncommitted copy. Do not commit the replacements.

- `<VAS_SMB_MERCHANT_ID>` — Sandbox merchant id
- `<VAS_SMB_API_KEY_ID>` — Sandbox REST Key ID
- `<VAS_SMB_SECRET_KEY>` — Sandbox shared secret key pair value for JWT
- `<VAS_SMB_P12_PATH>` — local Sandbox P12 path
- `<VAS_SMB_P12_PASSWORD>` — Sandbox P12 password
- `<P12_KEY_ID>` — JWT `kid`
- `<JWS_FROM_P12>` — JWT signed locally from that P12
- `<CARD_NUMBER>`
- `<CARD_EXPIRATION_MONTH>`
- `<CARD_EXPIRATION_YEAR>`
- `<CARD_SECURITY_CODE>`

Then fill local signing values:

- `<DIGEST_SHA256_BASE64>`
- `<JWT_IAT_UNIX>`
- `<JWT_EXP_UNIX>`
- `<JWT_JTI_UUID>`

Authentication is JWT only. JWT request headers do not include `v-c-date`.

### ANET login and key stay retired

ANET API Login ID and Transaction Key are **not** on the provide list for the VAS Sandbox call.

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

After you replace placeholders in an uncommitted copy:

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
| Claude or Copilot MCP | same identity and SIM smoke in [`docs/client-test-windows.md`](client-test-windows.md) | server missing, stale identity paragraph, or no tool call |
| Cursor SIM map | Unified Checkout locked path | wrong product or empty mapping |
| Cursor SIM field map | `x_tran_key` present | no field map |
| Cursor Sandbox AIM flow | VAS Sandbox host + `/pts/v2/payments` | VAS Production host or an Authorize.Net host in Sandbox flow text |
| Cursor environment guide | four API hosts: ANET Production/Sandbox and VAS Sandbox/Production, plus SMB portals | ANET host on visaacceptance.com, or VAS host on authorize.net |
| Cursor `apitest` alias | both ANET Sandbox and VAS Sandbox hosts | alias treated as belonging to only one system |
| unittest | all tests OK, exit 0 | any failing test |
| smoke | every check PASS, exit 0 | any FAIL |
| eval | no rule violations and no baseline regressions | any violation or regression |
| Sandbox gate on committed example | exit 1, placeholders listed, no POST | exit 0 while placeholders remain, or any network send |
| Sandbox gate on filled uncommitted copy | exit 0, no POST | leftover placeholders, or Production host in the copy |
| Live Sandbox payment | not part of this guide | any POST unless you later authorize it |

## 8. What this guide does not do

- Live charge or Pay by Link execution in this MCP (`@visaacceptance/mcp` owns live Pay by Link tools)
- Live Sandbox POST from `scripts/spot_check_aim_cas.py`
- Treating a green unittest or smoke run as sample-demo or Sandbox proof

Install steps, including pipx and uvx, are in `docs/install.md`. Cursor uses `.cursor/mcp.json`. Claude and GitHub Copilot steps are in `docs/client-test-windows.md`.

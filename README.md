# ANET → VAS SMB Guidance/Blueprint MCP

Local **Model Context Protocol** server that helps AI assistants **draft blueprints/guides** and **concrete code-change suggestions** for moving integrations from **Authorize.Net (ANET)** to **Visa Acceptance Solutions for SMB**.

Modeled on [CyberSource Developer MCP](https://github.com/CyberSource/cybersource-developer-mcp): Python **FastMCP**, **stdio**, dependencies `mcp` and `pydantic`, env-based config (no secrets in repo).

**Primary product:** guidance — not live transaction execution. There is no dual run.

## What it does (0.8.0)

| Tool | Purpose |
|------|---------|
| `get_guidance_identity` | Package version, JWT-only auth paragraph, required tools, identity source stamp, and the official Authorize.Net, VAS, and VAS SMB hubs. Quote this before a scan continues |
| `inventory_anet_integration` | Identify the Authorize.Net product and companions from excerpts and list open questions |
| `gather_anet_excerpts` | Accept a local path, GitHub URL, or owner/repo, refuse secret files (`.env*`, keys and certs, `secrets.*`, `.npmrc`, `credentials*`; `appsettings*.json` is read with secret values masked), skip links that leave the folder, huge, binary, and vendored files, build excerpts, then inventory them. A local `source` must stay inside the client's workspace roots when those roots are known. With no source it checks the client's workspace roots and asks the user (MCP elicitation), or returns a `needs_target` question. It never guesses a target. A GitHub URL without a branch uses the default branch. Without `ANET_VAS_SMB_GITHUB_TOKEN`, only public repositories are read. Set that opt-in variable for private repos (see `docs/install.md`; the token is never printed). Ambient `GITHUB_TOKEN` and `GH_TOKEN` are not used |
| `write_discovery_report` | Discovery report for one audience: `merchant_developer`, `isv_developer`, `sales_engineer`, `merchant_owner`, or `support` (everyday names such as "Sales Engineer", "owner", "dev", "ISV", "support agent" also work). Developers get `ANET_DISCOVERY.md` content with file evidence and open questions; `merchant_owner` gets a plain-language summary with a to-do list and rough timeline; `sales_engineer` gets a scoping sheet (effort per workstream, phases, risk register, business questions, entitlement checks). Pass `hint` ("Virtual Terminal") for a merchant with little or no code |
| `suggest_enhancements` | Optional VAS SMB features the merchant does not use on Authorize.Net today, with rough effort and what each improves |
| `draft_move_plan` | Full move plan from inventory findings and user answers: one section per workstream found in the code (checkout, server charge, CIM to TMS, ARB to Subscriptions, webhooks, reporting, Authorize.Net refund-only path, plugin swap), each with files and lines, catalog endpoints, its own open questions, and Sandbox checks; questions grouped "needed to start" and "needed before go-live". Pass `scan_id` from gather or inventory instead of re-sending files JSON |
| `propose_file_writes` | Read-only dry-run file proposals after required answers. Never writes the merchant tree. Refuses secret paths, editor and agent config, package manifests, git hook and CI paths, card numbers, literal keys, and leftover request-signature code. Writes are limited to source-file extensions. Replacing an existing file needs `answers.overwrite=yes`; the dry run shows a diff |
| `apply_file_writes` | Opt-in write of accepted proposals. Lists the files and the root, asks the user to confirm, and refuses a `root` outside the workspace or the resolved scan target. Never auto-writes the merchant tree |
| `check_replacement` | Compare replacement excerpts with the inventoried destination, inventory findings, and the answers. CIM/ARB acknowledgment required before pass when those companions were detected |
| `get_compile_test_commands` | Language-aware compile/test commands and expected outcomes only. Does not run them or send a payment |
| `get_integration_overview` | Platform briefing + workflow |
| `get_product_mapping_table` | Locked destinations plus products that follow the current integration |
| `draft_integration_blueprint` | Markdown blueprint for a style/env/JWT form/focus. Blueprint ids are on resource `catalog://blueprints` |
| `suggest_code_changes` | File-level change suggestions |
| `get_environment_guide` | ANET XML hosts and VAS Sandbox vs Production hosts and portals. `topic=hosts` returns the Production/Sandbox host and portal inventory |
| `get_response_code_guide` | Testing outcomes from the official response-code page. Payment decline status is `DECLINED`. Points the developer at the official Sandbox test-data pages. Does not paste a test-card table or fill a test card into a replacement. Held-for-review labels are described separately and are not an official pairing |
| `get_integration_style_guide` | Hosted vs custom |
| `list_vas_smb_apis` | Curated API catalog |
| `map_anet_concept` | SIM/DPM/AIM/… → VAS with mapping depth |
| `get_field_map` | ANET fields → VAS fields, including Reporting, ACH/eCheck, wallets, PayPal, 3DS, AVS, CVV |
| `get_catalog_endpoint` | Required and optional properties plus per-endpoint MLE for a catalog path this MCP already names, with source stamps and official hubs. Missing merchant values stay questions. Sensitive answered values are not printed |
| `get_integration_flow` | Step flows on Sandbox or Production |
| `get_api_sample` | Minimal request/response samples with placeholders only |
| `get_auth_guidance` | **JWT only**: setup steps for P12, shared secret key pair, or REST Client SDK after that form is answered. Unanswered `jwt` asks. REST Client SDK install and config wait for `rest_sdk`. MLE shapes without crypto samples |
| `troubleshoot_integration` | Wrong host, auth mismatch, webhook signature, capture-context expiry, Flex vs UC |
| `get_move_checklist` | Modify-existing vs build-new, Sandbox-then-Production cutover; `audience=merchant_owner` or `sales_engineer` gives a plain-language checklist |
| `read_move_state` | Load the optional opt-in workspace ledger `ANET_MOVE_STATE.json` |
| `save_move_state` | Write that ledger only after `confirm=yes` and, when the client supports it, elicitation |
| `get_code_template` | Placeholder sketches (env names only). Omitted language asks. |
| `validate_request_payload` | Offline check of a draft placeholder JSON payload against the bundled catalog. Does not send a payment |
| `inspect_jwt_structure` | Lint unsigned JWT headers and claims for common 401 causes. Refuses a compact JWT, a signature, or a secret |
| `inspect_uc_capture_context` | Inspect decoded Unified Checkout capture-context claims for session and browser-mount failures |
| `map_anet_response_code` | Map Authorize.Net response, AVS, CVV, and eCheck codes to VAS SMB fields. Does not invent a 1:1 reasonCode crosswalk |
| `export_move_backlog` | Export `draft_move_plan` workstreams as Markdown, CSV, or JSON tickets |

This MCP makes no authenticated VAS call. After Sandbox keys exist, the developer proves them with their own code, the official REST Client SDK, or `python scripts/verify_sandbox_credentials.py --confirm yes`. That script is not an MCP tool. It sends one signed, read-only GET to the Sandbox host, never sends a payment, and never prints secrets.

Required assistant order: `get_guidance_identity` → `inventory_anet_integration` (or `gather_anet_excerpts`) → `write_discovery_report` → questionnaire when unidentified, then `map_anet_concept` → ask open questions → `draft_move_plan` → lookup tools the destination needs (`get_field_map`, `get_integration_flow`, `get_auth_guidance`, `get_environment_guide`, `get_response_code_guide`, `get_catalog_endpoint`, `get_api_sample`) → `get_code_template` → `draft_integration_blueprint` and `suggest_code_changes` → optional dry-run `propose_file_writes` → optional opt-in `apply_file_writes` → `check_replacement` → `get_compile_test_commands` → `get_move_checklist` only before Production. MCP prompts `anet_to_vas_workflow` and `troubleshoot_vas_smb` encode that sequence. Other prompts cover repo assessment, MLE 2027 readiness, cutover audit, and post-cutover triage. A sample, a usual option, and silence are not answers. There is no full unattended autonomy mode. Leave one `anet-vas-smb-mcp` server connected.

Load the router skill at `skills/anet-to-vas-smb-move/SKILL.md`, or from `.agents/skills/anet-to-vas-smb-move/`, `.claude/skills/anet-to-vas-smb-move/`, or `.github/skills/anet-to-vas-smb-move/`. After inventory names the product, open the matching reference. A client that only has the MCP connection can read the same text from resources `skill://anet-to-vas-smb-move` and one resource per destination reference. Catalog facts stay in the tools. An installed package (pipx, uvx, pip) serves the same skill text from a copy bundled into the wheel.

### The move: VAS SMB package, plugins, and cutover notices

This guide treats the work as a **move** from Authorize.Net to VAS SMB, which runs on the Cybersource platform.

- **VAS SMB package.** Plans build only on Virtual Terminal, Reports, Search, REST API, Unified Checkout, Flex, TMS, Subscriptions, Pay by Link, FME, 3DS / Payer Authentication, Webhooks, and MLE. Anything else is marked confirm entitlement. Source: `config/move_catalog.json`.
- **Platform plugins.** When the scan shows Adobe Commerce, OpenCart, PrestaShop, Shopify, WooCommerce, or NetSuite with an Authorize.Net module, the move is a plugin swap to the listed VAS SMB replacement. QuickBooks and Sage replacements are coming soon.
- **Stored cards.** Code and system changes for TMS and Subscriptions are in scope. Existing CIM profiles and ARB subscriptions need the official PCI-compliant data transfer.
- **Refunds after cutover.** Payments taken on Authorize.Net are still refunded or voided there. `check_replacement` accepts a refund/void-only Authorize.Net path when `anet_legacy_refund_path` is answered yes, and still flags any new Authorize.Net charge.
- **Enhancements.** Optional VAS SMB features wait until the core move is mapped and a destination is locked.

### Subagents

`.claude/agents/` holds subagent definitions for Claude Code: `anet-scanner` (read-only scan of large repos), `anet-move-planner`, `anet-move-implementer` (one per area), `anet-move-reviewer` (PCI and security), and `anet-move-test-planner`.

### Locked product mappings

| ANET | VAS |
|------|-----|
| SIM, DPM | Unified Checkout |
| AIM, ANET API (XML or JSON) | Direct custom API REST |
| SOAP ARB or CIM | Subscriptions or TMS |
| Simple Checkout | Pay by Link |
| Relay Response | Unified Checkout and/or Webhooks |
| Silent Post | Webhooks |

Unified Checkout is the locked hosted and card-on-page destination. Flex only when Unified Checkout cannot do the job shown in the code. Do not ask the merchant to pick destination.

Additional products follow the current integration: Payments, Reporting, ACH/eCheck, Apple Pay, Google Pay, PayPal, 3DS/Payer Auth, AVS, and CVV. Hosted checkout goes to Unified Checkout. A direct API goes to the matching REST path. AVS and CVV stay on that card-payment path.

ANET XML hosts stay separate: Production `https://api.authorize.net/xml/v1/request.api`, Sandbox `https://apitest.authorize.net/xml/v1/request.api`. The prefix `apitest` is shared and is not a VAS-only alias. Direct eCheck debit uses `POST /pts/v2/payments` on the locked VAS hosts. Authorize.Net webhook management uses Sandbox `POST https://apitest.authorize.net/rest/v1/webhooks` and Production `POST https://api.authorize.net/rest/v1/webhooks`.

Official docs:

- Authorize.Net: https://developer.authorize.net
- VAS: https://docs.visaacceptance.com/vas/experience/
- VAS SMB: https://docs.visaacceptance.com/smb/experience/
- Response codes: https://developer.visaacceptance.com/api/reference/response-codes.html
- Sandbox testing guide: https://developer.visaacceptance.com/hello-world/testing-guide.html
- Payments Sandbox test data: https://docs.visaacceptance.com/experience/merchant/payments/payments-enterprise/get-started-payments/
- Unified Checkout Sandbox test cards: https://docs.visaacceptance.com/experience/merchant/checkout/unified-checkout/testing/test-cards/test-cards/

## Run and test

Step-by-step Windows guide: **[`docs/run-and-test.md`](docs/run-and-test.md)**  
(prerequisites, editable venv, Cursor MCP reload, Cursor smoke, unittest/smoke/eval, AIM Sandbox placeholders, and expected pass/fail).

Claude Desktop, Claude Code, and GitHub Copilot in Visual Studio Code: **[`docs/client-test-windows.md`](docs/client-test-windows.md)**.

Offline end-to-end eval: `python -m tests.eval.run --report eval.json --baseline tests/eval/baseline.json` (corpus, scoring, and how to add a case: [`tests/eval/README.md`](tests/eval/README.md)). Gather, inventory, discovery report, plan, propose, apply, and replacement check return native MCP `structuredContent`. Set `ANET_VAS_STRUCTURED=1` to also append a small machine-readable `json` block to those markdown replies.

## Install

Install the command once and point any MCP client at it. Full steps, client configs (Cursor, Claude Desktop, Claude Code, GitHub Copilot in VS Code), and the release process: **[`docs/install.md`](docs/install.md)**. Windows client test steps: **[`docs/client-test-windows.md`](docs/client-test-windows.md)**. Sample demos: https://github.com/adthomps/anet-demo-samples. Sample-demo ladder: **[`docs/sample-demo-ladder-runbook.md`](docs/sample-demo-ladder-runbook.md)**.

```bash
pipx install git+https://github.com/adthomps/apt-anet-to-vas-smb-api
anet-vas-smb-mcp --help
```

After the first PyPI release: `pipx install anet-vas-smb-mcp` or `uvx anet-vas-smb-mcp start`.

## Quick start from a checkout

From the repository root:

Windows:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e .
anet-vas-smb-mcp --help
```

Linux or macOS:

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -e .
anet-vas-smb-mcp --help
```

Guidance tools need **no credentials**. Copy `.env.example` only when documenting env wiring.

### Tests (no network / no secrets)

This repository does not use GitHub Actions. Merge on GitHub, then run the build and tests in Visual Studio Code.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Linux or macOS: `.venv/bin/python -m unittest discover -s tests -v`

Optional broader smoke: `.\.venv\Scripts\python.exe scripts\smoke_mcp_tools.py` (Linux/macOS: `.venv/bin/python scripts/smoke_mcp_tools.py`)

Offline eval: `.\.venv\Scripts\python.exe -m tests.eval.run --report eval.json --baseline tests/eval/baseline.json` (Linux/macOS: `.venv/bin/python -m tests.eval.run --report eval.json --baseline tests/eval/baseline.json`)

Local wheel build: install `build`, run `python -m build`, then `python scripts/check_dist.py dist`. Full Windows and Linux commands are in [`docs/install.md`](docs/install.md).

AIM Sandbox spot-check example (placeholders only, no live POST): `examples/aim-cas-spot-check/README.md`

```powershell
.\.venv\Scripts\python.exe scripts\spot_check_aim_cas.py
```

That gate fails while placeholders remain and never sends a Sandbox payment.

### Cursor MCP config (Windows)

See **`docs/run-and-test.md`**, `.cursor/mcp.json` / `.cursor/mcp.json.example`, and **`docs/cursor-mcp-windows.md`**.

Open this repo root in Cursor → **Customize → MCPs** → enable **`anet-vas-smb-mcp`** (search **MCP**, not `mpc`). User-level copy also lives at `%USERPROFILE%\.cursor\mcp.json`.

## Environments & styles

- **VAS Sandbox** (`https://apitest.visaacceptance.com`) and **VAS Production** (`https://api.visaacceptance.com`) via `VAS_SMB_RUN_ENVIRONMENT`
- **VAS SMB portals**: Sandbox `https://cte.acceptance.visa.com/`, Production `https://acceptance.visa.com/`
- **ANET Sandbox** (`https://apitest.authorize.net/xml/v1/request.api`) and **ANET Production** (`https://api.authorize.net/xml/v1/request.api`) name the old XML hosts only
- **Hosted** (Unified Checkout first, Pay by Link) and **custom** (direct REST)

## Auth

JWT only. Three forms stay available. No one form is the default. Ask when the code does not show the form.

- P12 certificate
- shared secret key pair
- REST Client SDK

Create Sandbox keys on `https://cte.acceptance.visa.com/`. Create Production keys on `https://acceptance.visa.com/`. Call `get_auth_guidance` with the answered form. REST Client SDK install and config help is returned only after `rest_sdk` is answered.

This guide uses JWT only. Finish the JWT and MLE update by March 2027. Treat Optional request and response MLE as required.

## Layout

```
src/anet_vas_smb_mcp/
  server.py
  config/api_catalog.json        # curated catalog (no OpenAPI ingest)
  config/guidance_catalog.json   # field maps, flows, samples, troubleshooting
  config/move_catalog.json       # VAS SMB package, platform plugin replacements, enhancements, audiences
  domain/                   # inventory, detection, questions, plan, replacement check, write policy
  prompts/
  tools/                    # MCP tool handlers
  services/                 # local and GitHub scanners, move state, session store
examples/sim-unified-checkout-demo/   # in-repo SIM local test fixture; not the sample-demo set. Sample demos: https://github.com/adthomps/anet-demo-samples
examples/aim-cas-spot-check/          # in-repo Sandbox spot-check fixture; not the sample-demo set
skills/anet-to-vas-smb-move/         # loadable router skill and destination references
.claude/agents/               # scanner, planner, implementer, reviewer, test-planner subagents
tests/                        # stdlib unittest, no network / no secrets; tests/fixtures holds small ANET sample trees
```

## Related

- Repo: https://github.com/adthomps/apt-anet-to-vas-smb-api
- CyberSource Developer MCP: https://github.com/CyberSource/cybersource-developer-mcp
- Visa live Pay by Link MCP (separate): `@visaacceptance/mcp`

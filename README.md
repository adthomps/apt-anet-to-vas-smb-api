# ANET → VAS SMB Guidance/Blueprint MCP

Local **Model Context Protocol** server that helps AI assistants **draft blueprints/guides** and **concrete code-change suggestions** for migrating or building integrations from **Authorize.Net (ANET)** to **Visa Acceptance Solutions for SMB**.

Modeled on [CyberSource Developer MCP](https://github.com/CyberSource/cybersource-developer-mcp): Python **FastMCP**, **stdio**, light deps (`mcp`, `requests`), env-based config (no secrets in repo).

**Primary product:** guidance — not live transaction execution.

## What it does (0.3.1)

| Tool | Purpose |
|------|---------|
| `get_integration_overview` | Platform briefing + workflow |
| `get_product_mapping_table` | Locked destinations plus pick rules, retired ANET pieces, replacements, auth, env, hosted/custom hints, `@visaacceptance/mcp` non-duplication |
| `list_blueprints` | Curated hosted/custom blueprints |
| `draft_integration_blueprint` | Markdown blueprint for a style/env/auth/focus |
| `suggest_code_changes` | File-level change suggestions |
| `get_environment_guide` | ANET XML hosts and VAS sandbox/CAS vs production |
| `get_integration_style_guide` | Hosted vs custom |
| `list_vas_smb_apis` | Curated API catalog |
| `map_anet_concept` | SIM/DPM/AIM/… → VAS with the same mapping depth as the table |
| `get_field_map` | ANET fields → VAS fields (SIM/DPM, AIM/API, Relay, Silent Post, Invoicing, Simple Checkout, CIM, ARB) |
| `get_integration_flow` | Step flows on sandbox/CAS or production (UC, Flex, custom REST, CIM→TMS, ARB→RBS, webhooks; Pay by Link/Invoicing pointers) |
| `get_api_sample` | Minimal request/response samples with placeholders only |
| `get_auth_guidance` | **JWT and HTTP Signature**: headers/claims, digest, clock skew, common 401 causes |
| `troubleshoot_integration` | Wrong host, auth mismatch, webhook signature, capture-context expiry, Flex vs UC |
| `get_migration_checklist` | Modify-existing vs build-new, sandbox-then-production cutover |
| `get_code_template` | Placeholder sketches (env names only) |
| `check_credential_status` | Optional env presence helper |

Required assistant order: `map_anet_concept` → `get_field_map` → `get_integration_flow` → `draft_integration_blueprint` → `suggest_code_changes`. MCP prompts `anet_to_vas_workflow` and `troubleshoot_vas_smb` encode that sequence.

### Locked product mappings

| ANET | VAS |
|------|-----|
| SIM, DPM | Unified Checkout or Flex |
| AIM, ANET API (XML, JSON, SOAP) | Direct custom API REST |
| Invoicing | Invoicing |
| Simple Checkout | Pay by Link |
| Relay Response | Unified Checkout or Flex and/or Webhooks |
| Silent Post | Webhooks |

Each locked path also returns: when to pick UC vs Flex (and when Webhooks are required with Relay Response); ANET pieces that go away; replacements; JWT and HTTP Signature notes; VAS sandbox/CAS (`https://apitest.visaacceptance.com`) vs VAS production (`https://api.visaacceptance.com`); hosted vs custom code-change hints; and a reminder not to duplicate `@visaacceptance/mcp` for Invoicing / Pay by Link.

ANET XML hosts stay separate: production `https://api.authorize.net/xml/v1/request.api`, sandbox `https://apitest.authorize.net/xml/v1/request.api`. The prefix `apitest` is shared and is not a VAS-only alias.

## Run and test

Step-by-step Windows guide: **[`docs/run-and-test.md`](docs/run-and-test.md)**  
(prerequisites, editable venv, Cursor MCP reload, Cursor smoke, unittest/smoke, AIM CAS placeholders, expected pass/fail, what is not published yet).

## Quick start (light POC)

```powershell
cd "C:\Users\sanch\Documents\Github-New\APT ANET to VAS SMB MCP API"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e .
anet-vas-smb-mcp --help
```

Guidance tools need **no credentials**. Copy `.env.example` only when documenting env wiring.

### Tests (no network / no secrets)

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Optional broader smoke: `.\.venv\Scripts\python.exe scripts\smoke_mcp_tools.py`

AIM CAS spot-check example (placeholders only, no live POST): `examples/aim-cas-spot-check/README.md`

```powershell
.\.venv\Scripts\python.exe scripts\spot_check_aim_cas.py
```

That gate fails while placeholders remain and never sends a CAS payment.

### Cursor MCP config (Windows)

See **`docs/run-and-test.md`**, `.cursor/mcp.json` / `.cursor/mcp.json.example`, and **`docs/cursor-mcp-windows.md`**.

Open this repo root in Cursor → **Customize → MCPs** → enable **`anet-vas-smb-mcp`** (search **MCP**, not `mpc`). User-level copy also lives at `%USERPROFILE%\.cursor\mcp.json` on this Surface.

## Environments & styles

- **VAS CAS/sandbox** (`https://apitest.visaacceptance.com`) and **VAS production** (`https://api.visaacceptance.com`) via `VAS_SMB_RUN_ENVIRONMENT`
- **ANET sandbox** (`https://apitest.authorize.net/xml/v1/request.api`) and **ANET production** (`https://api.authorize.net/xml/v1/request.api`) for dual-run XML only
- **Hosted** (UC / Microform / Pay by Link / Invoicing) and **custom** (direct REST)

## Auth

Supports guidance for **both**:

- HTTP Signature (shared secret) — fast sandbox POC
- JWT (certificate / P12) — preferred for new / MLE-ready work

## Layout

```
src/anet_vas_smb_mcp/
  server.py
  config/api_catalog.json        # curated catalog (no OpenAPI ingest)
  config/guidance_catalog.json   # field maps, flows, samples, troubleshooting
  prompts/
  tools/                    # migration + blueprint (+ credential helper)
  services/                 # JWT + HTTP Signature guidance helpers
skills/
tests/                        # stdlib unittest, no network / no secrets
```

## Related

- Repo: https://github.com/adthomps/apt-anet-to-vas-smb-api
- CyberSource Developer MCP: https://github.com/CyberSource/cybersource-developer-mcp
- Visa live invoice/link MCP (separate): `@visaacceptance/mcp`

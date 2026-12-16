# ANET → VAS SMB Guidance/Blueprint MCP

Local **Model Context Protocol** server that helps AI assistants **draft blueprints/guides** and **concrete code-change suggestions** for migrating or building integrations from **Authorize.Net (ANET)** to **Visa Acceptance Solutions for SMB**.

Modeled on [CyberSource Developer MCP](https://github.com/CyberSource/cybersource-developer-mcp): Python **FastMCP**, **stdio**, light deps (`mcp`, `requests`), env-based config (no secrets in repo).

**Primary product:** guidance — not live transaction execution.

## What it does (0.2.2)

| Tool | Purpose |
|------|---------|
| `get_integration_overview` | Platform briefing + workflow |
| `get_product_mapping_table` | Locked destinations plus pick rules, retired ANET pieces, replacements, auth, env, hosted/custom hints, `@visaacceptance/mcp` non-duplication |
| `list_blueprints` | Curated hosted/custom blueprints |
| `draft_integration_blueprint` | Markdown blueprint for a style/env/auth/focus |
| `suggest_code_changes` | File-level change suggestions |
| `get_environment_guide` | Sandbox/CAS vs production |
| `get_integration_style_guide` | Hosted vs custom |
| `list_vas_smb_apis` | Curated API catalog |
| `map_anet_concept` | SIM/DPM/AIM/… → VAS with the same mapping depth as the table |
| `get_auth_guidance` | **JWT and HTTP Signature** (both supported) |
| `get_migration_checklist` | Cutover checklist |
| `get_code_template` | Placeholder sketches (env names only) |
| `check_credential_status` | Optional env presence helper |

### Locked product mappings

| ANET | VAS |
|------|-----|
| SIM, DPM | Unified Checkout or Flex |
| AIM, ANET API (XML, JSON, SOAP) | Direct custom API REST |
| Invoicing | Invoicing |
| Simple Checkout | Pay by Link |
| Relay Response | Unified Checkout or Flex and/or Webhooks |
| Silent Post | Webhooks |

Each locked path also returns: when to pick UC vs Flex (and when Webhooks are required with Relay Response); ANET pieces that go away; replacements; JWT and HTTP Signature notes; sandbox/CAS (`apitest.visaacceptance.com`) vs production; hosted vs custom code-change hints; and a reminder not to duplicate `@visaacceptance/mcp` for Invoicing / Pay by Link.

## Quick start (light POC)

```powershell
cd "C:\Users\sanch\Documents\Github-New\APT ANET to VAS SMB MCP API"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e .
anet-vas-smb-mcp --help
```

Guidance tools need **no credentials**. Copy `.env.example` only when documenting env wiring.

### Cursor MCP config (Windows)

See `.cursor/mcp.json` / `.cursor/mcp.json.example` and **`docs/cursor-mcp-windows.md`**.

Open this repo root in Cursor → **Customize → MCPs** → enable **`anet-vas-smb-mcp`** (search **MCP**, not `mpc`). User-level copy also lives at `%USERPROFILE%\.cursor\mcp.json` on this Surface.

## Environments & styles

- **Sandbox/CAS** and **production/live** hosts via `VAS_SMB_RUN_ENVIRONMENT`
- **Hosted** (UC / Microform / Pay by Link / Invoicing) and **custom** (direct REST)

## Auth

Supports guidance for **both**:

- HTTP Signature (shared secret) — fast sandbox POC
- JWT (certificate / P12) — preferred for new / MLE-ready work

## Layout

```
src/anet_vas_smb_mcp/
  server.py
  config/api_catalog.json   # curated catalog (no OpenAPI ingest)
  prompts/
  tools/                    # migration + blueprint (+ credential helper)
  services/                 # JWT + HTTP Signature guidance helpers
skills/
```

## Related

- Repo: https://github.com/adthomps/apt-anet-to-vas-smb-api
- CyberSource Developer MCP: https://github.com/CyberSource/cybersource-developer-mcp
- Visa live invoice/link MCP (separate): `@visaacceptance/mcp`

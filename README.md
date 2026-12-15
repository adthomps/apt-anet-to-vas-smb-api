# ANET → VAS SMB Integration/API MCP

Local **Model Context Protocol** server that helps AI assistants migrate and integrate from **Authorize.Net (ANET)** to **Visa Acceptance Solutions for SMB** REST APIs.

Scaffolded after [CyberSource Developer MCP](https://github.com/CyberSource/cybersource-developer-mcp): Python **FastMCP**, **stdio**, pipx/uvx-friendly console script, rich tool docstrings, `skills/` beside the server, and env-based config (no secrets in repo).

## What it does (0.1.0)

| Tool | Needs credentials? | Purpose |
|------|--------------------|---------|
| `get_integration_overview` | No | Platform briefing, deadlines, doc links |
| `list_vas_smb_apis` | No | Catalog of VAS SMB API products |
| `map_anet_concept` | No | Map AIM/CIM/ARB/… → REST |
| `get_auth_guidance` | No | HTTP Signature / JWT / OAuth / partner key |
| `get_migration_checklist` | No | Cutover checklist |
| `get_code_template` | No | Placeholder sketches (env names only) |
| `check_credential_status` | Presence check | Reports which env vars are set |
| `ping_environment` | Scaffold | No network call yet |

Live invoice/payment calling is **not** enabled in this scaffold. For an official live MCP today, see Visa’s `@visaacceptance/mcp` (invoices / Pay by Link).

## Quick start

```powershell
cd "C:\Users\sanch\Documents\Github-New\APT ANET to VAS SMB MCP API"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e .
anet-vas-smb-mcp --help
```

Copy `.env.example` → `.env` only if you plan to enable live tools later. Docs tools run without credentials.

### Cursor / Claude MCP config

See `.cursor/mcp.json.example`. Editable install example:

```json
{
  "mcpServers": {
    "anet-vas-smb-mcp": {
      "timeout": 120,
      "type": "stdio",
      "command": "anet-vas-smb-mcp",
      "args": ["start", "--enable-logging"],
      "env": {}
    }
  }
}
```

Or run via module from the venv Python path if the console script is not on `PATH`.

## Layout

```
src/anet_vas_smb_mcp/
  server.py          # FastMCP tools + CLI main
  config/            # settings + api_catalog.json
  prompts/           # security / errors / guidance copy
  tools/             # migration + live handlers
  services/          # auth/signing stubs
  utils/             # paths, catalog loader
skills/              # agent skills (Cybersource-style)
```

Cache/logs (when enabled): `~/.anet_vas_smb_mcp/`

## Credentials (placeholders only)

| Env var | Role |
|---------|------|
| `VAS_SMB_MERCHANT_ID` | Merchant / org id |
| `VAS_SMB_API_KEY_ID` | REST Key ID |
| `VAS_SMB_SECRET_KEY` | Shared secret (HTTP Signature) |
| `VAS_SMB_RUN_ENVIRONMENT` | API host (sandbox/prod) |
| `VAS_SMB_AUTH_MODE` | `http_signature` or `jwt` |
| `VAS_SMB_P12_PATH` / `VAS_SMB_P12_PASSWORD` | JWT certificate mode |
| `VAS_SMB_SOLUTION_ID` | Partner solution id |

Create keys in Business Center → **Settings → Integrations**. Shared secrets are shown once.

## Related projects

- CyberSource Developer MCP (docs/codegen): https://github.com/CyberSource/cybersource-developer-mcp
- Visa Acceptance Agent Toolkit MCP: `@visaacceptance/mcp`
- VAS SMB Integrations docs: Authorize.Net / Visa Acceptance developer portals

## Status

Alpha scaffold. Prefer expanding catalog + optional live HTTP Signature/JWT client after product decisions (see project docs for open questions).

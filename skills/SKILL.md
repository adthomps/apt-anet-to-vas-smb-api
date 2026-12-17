---
name: anet-vas-smb-best-practices
description: Draft blueprints and code-change suggestions for Authorize.Net → Visa Acceptance Solutions SMB (hosted + custom, sandbox + production, JWT + HTTP Signature).
---

# ANET → VAS SMB best practices

## Product intent

Help draft **blueprints/guides** and **concrete code-change suggestions**. Do not treat this MCP as a live charge executor.

## When to use

Migrating ANET, building a new VAS SMB integration, choosing hosted vs custom, wiring sandbox/CAS vs production, or comparing JWT vs HTTP Signature.

## Locked product mappings

| ANET | VAS |
|------|-----|
| SIM, DPM | Unified Checkout or Flex |
| AIM, ANET API (XML, JSON, SOAP) | Direct custom API REST |
| Invoicing | Invoicing |
| Simple Checkout | Pay by Link |
| Relay Response | Unified Checkout or Flex and/or Webhooks |
| Silent Post | Webhooks |

Each mapping from `get_product_mapping_table` / `map_anet_concept` also returns pick rules, retired ANET pieces, replacements, JWT + HTTP Signature notes, sandbox/CAS vs production, hosted vs custom hints, and do-not-duplicate notes for `@visaacceptance/mcp`.

## Required tool order

Always call tools in this order. Do not draft code changes from memory.

1. `map_anet_concept` / `get_product_mapping_table`
2. `get_field_map` (include `CIM` when customer profiles exist)
3. `get_integration_flow` for the destination (`sandbox`/`cas` first, then `production`)
4. `get_auth_guidance` for **both** JWT and HTTP Signature
5. `get_api_sample` for placeholder bodies/headers
6. `draft_integration_blueprint` with `path_mode=modify_existing` or `build_new`
7. `suggest_code_changes`
8. `troubleshoot_integration` when symptoms appear
9. `get_migration_checklist` before production cutover

## Guidance

1. Support **both** auth modes; prefer JWT for greenfield; HTTP Signature OK for fast POC with a JWT plan.
2. Cover **VAS CAS/sandbox** (`https://apitest.visaacceptance.com`) and **VAS production** (`https://api.visaacceptance.com`). Dual-run ANET XML stays on `https://apitest.authorize.net/xml/v1/request.api` (sandbox) and `https://api.authorize.net/xml/v1/request.api` (production). Do not treat `apitest` as a VAS-only alias.
3. Cover **hosted + custom**.
4. Pay by Link and Invoicing live execution stays on `@visaacceptance/mcp`. This MCP only drafts those moves.
5. Never invent credentials; use env placeholders only.

## Related MCP tools

- `map_anet_concept`, `get_product_mapping_table`, `get_field_map`
- `get_integration_flow`, `get_api_sample`, `troubleshoot_integration`
- `list_blueprints`, `draft_integration_blueprint`, `suggest_code_changes`
- `get_environment_guide`, `get_integration_style_guide`
- `get_auth_guidance`, `get_code_template`, `get_migration_checklist`
- Prompts: `anet_to_vas_workflow`, `troubleshoot_vas_smb`

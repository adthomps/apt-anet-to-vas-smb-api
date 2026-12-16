---
name: anet-vas-smb-best-practices
description: Draft blueprints and code-change suggestions for Authorize.Net → Visa Acceptance Solutions SMB (hosted + custom, sandbox + production, JWT + HTTP Signature).
---

# ANET → VAS SMB best practices

## Product intent

Help draft **blueprints/guides** and **code-change suggestions**. Do not treat this MCP as a live charge executor.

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

## Guidance

1. Call `get_product_mapping_table` / `map_anet_concept` for locked products.
2. Start with `draft_integration_blueprint` (style, environment, auth_mode, focus).
3. Follow with `suggest_code_changes` for repo-level edits.
4. Support **both** auth modes; prefer JWT for greenfield; HTTP Signature OK for fast POC with a JWT plan.
5. Cover **sandbox/CAS and production** and **hosted + custom**.
6. Never invent credentials; use env placeholders only.

## Related MCP tools

- `get_product_mapping_table`, `map_anet_concept`
- `list_blueprints`, `draft_integration_blueprint`, `suggest_code_changes`
- `get_environment_guide`, `get_integration_style_guide`
- `get_auth_guidance`, `get_code_template`, `get_migration_checklist`

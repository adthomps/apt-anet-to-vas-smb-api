---
name: anet-vas-smb-best-practices
description: Draft blueprints and code-change suggestions for Authorize.Net → Visa Acceptance Solutions SMB (hosted + custom, Sandbox + Production, JWT only).
---

# ANET → VAS SMB best practices

## Product intent

Help draft **blueprints/guides** and **concrete code-change suggestions**. Do not treat this MCP as a live charge executor. There is no dual run.

## When to use

Migrating ANET, building a new VAS SMB integration, choosing hosted vs custom, wiring Sandbox vs Production, or wiring JWT.

## Locked product mappings

| ANET | VAS |
|------|-----|
| SIM, DPM | Unified Checkout or Flex |
| AIM, ANET API (XML, JSON, SOAP) | Direct custom API REST |
| Invoicing | Invoicing |
| Simple Checkout | Pay by Link |
| Relay Response | Unified Checkout or Flex and/or Webhooks |
| Silent Post | Webhooks |

Unified Checkout is preferred. Reference Flex only when there is no other option. Additional products follow the current integration.

Each mapping from `get_product_mapping_table` / `map_anet_concept` also returns pick rules, retired ANET pieces, replacements, JWT notes, Sandbox vs Production, hosted vs custom hints, and do-not-duplicate notes for `@visaacceptance/mcp`.

## Required tool order

Always call tools in this order. Do not draft code changes from memory.

1. `map_anet_concept` / `get_product_mapping_table`
2. `get_field_map` (include `CIM` when customer profiles exist)
3. `get_integration_flow` for the destination (`sandbox` first, then `production`)
4. `get_auth_guidance` for JWT
5. `get_host_inventory`
6. `get_response_code_guide`
7. `get_api_sample` for placeholder bodies/headers
8. `draft_integration_blueprint` with `path_mode=modify_existing` or `build_new`
9. `suggest_code_changes`
10. `troubleshoot_integration` when symptoms appear
11. `get_migration_checklist` before Production cutover

## Guidance

1. Use JWT only: P12 certificate, shared secret key pair, or REST Client SDK. Do not offer HTTP Signature.
2. Cover **VAS Sandbox** (`https://apitest.visaacceptance.com`) and **VAS Production** (`https://api.visaacceptance.com`). ANET XML stays on `https://apitest.authorize.net/xml/v1/request.api` (Sandbox) and `https://api.authorize.net/xml/v1/request.api` (Production). Do not treat `apitest` as a VAS-only alias.
3. VAS SMB portals: Sandbox `https://cte.acceptance.visa.com/`, Production `https://acceptance.visa.com/`. Direct eCheck debit uses `POST /pts/v2/payments` on the locked VAS hosts. Authorize.Net production webhook management is `POST https://api.authorize.net/rest/v1/webhooks`. Held-for-review labels stay separate and `responseCode` 4 stays unpaired.
4. Cover **hosted + custom**. Hosted checkout goes to Unified Checkout.
5. Pay by Link and Invoicing live execution stays on `@visaacceptance/mcp`. This MCP only drafts those moves.
6. Never invent credentials; use env placeholders only.
7. Existing CIM profiles and ARB subscriptions need a manual per-merchant move. Do not invent those steps.
8. Finish the JWT and MLE update by March 2027. Treat Optional MLE as required. Do not copy crypto samples.

## Related MCP tools

- `map_anet_concept`, `get_product_mapping_table`, `get_field_map`
- `get_integration_flow`, `get_api_sample`, `troubleshoot_integration`
- `list_blueprints`, `draft_integration_blueprint`, `suggest_code_changes`
- `get_environment_guide`, `get_host_inventory`, `get_response_code_guide`, `get_integration_style_guide`
- `get_auth_guidance`, `get_code_template`, `get_migration_checklist`
- Prompts: `anet_to_vas_workflow`, `troubleshoot_vas_smb`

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

1. `get_guidance_identity`. Quote the auth paragraph. Stop if it is stale.
2. `inventory_anet_integration` with source excerpts.
3. `map_anet_concept` / `get_product_mapping_table`
4. `get_field_map` (include `CIM` when customer profiles exist)
5. `get_integration_flow` for the destination (`sandbox` first, then `production`)
6. `get_auth_guidance` for the chosen JWT form
7. `get_host_inventory`
8. `get_response_code_guide`
9. `get_api_sample` for placeholder bodies/headers
10. Ask every open question. A sample, a usual option, and silence are not answers.
11. `draft_migration_plan` with those answers
12. `get_code_template` for the coding start. SIM uses `uc_session`, not `basic_payment`.
13. `draft_integration_blueprint` and `suggest_code_changes` with the same answers
14. `check_replacement` after the client writes the replacement
15. `troubleshoot_integration` when symptoms appear
16. `get_migration_checklist` before Production cutover

## Guidance

1. Use JWT only: P12 certificate, shared secret key pair, or REST Client SDK. Do not offer HTTP Signature.
2. Cover **VAS Sandbox** (`https://apitest.visaacceptance.com`) and **VAS Production** (`https://api.visaacceptance.com`). ANET XML stays on `https://apitest.authorize.net/xml/v1/request.api` (Sandbox) and `https://api.authorize.net/xml/v1/request.api` (Production). Do not treat `apitest` as a VAS-only alias.
3. VAS SMB portals: Sandbox `https://cte.acceptance.visa.com/`, Production `https://acceptance.visa.com/`. Direct eCheck debit uses `POST /pts/v2/payments` on the locked VAS hosts. Authorize.Net production webhook management is `POST https://api.authorize.net/rest/v1/webhooks`. Held-for-review labels stay separate and `responseCode` 4 stays unpaired.
4. Cover **hosted + custom**. Hosted checkout goes to Unified Checkout.
5. Pay by Link and Invoicing live execution stays on `@visaacceptance/mcp`. This MCP only drafts those moves.
6. Never invent credentials. Keep `VAS_SMB_*` names as placeholders and place them in the secret store the inventory showed. If the excerpts do not show the store, ask. Do not write a new secret-file layout. Do not copy `.env.example` to `.env` unless that is the store the inventory showed.
7. Ask whether this is a partner or technology-partner integration when the code and the answers do not show one. Do not add `solutionId` because a usual partner option exists. OAuth stays out.
8. The developer may keep status and error text. Do not log the capture-context JWT, the complete-result JWT, a PAN, or a CVV.
9. Existing CIM profiles and ARB subscriptions need a manual per-merchant move. Do not invent those steps.
10. Finish the JWT and MLE update by March 2027. Treat Optional MLE as required. Do not copy crypto samples.

## Related MCP tools

- `map_anet_concept`, `get_product_mapping_table`, `get_field_map`
- `get_integration_flow`, `get_api_sample`, `troubleshoot_integration`
- `list_blueprints`, `draft_integration_blueprint`, `suggest_code_changes`
- `get_environment_guide`, `get_host_inventory`, `get_response_code_guide`, `get_integration_style_guide`
- `get_auth_guidance`, `get_code_template`, `get_migration_checklist`
- Prompts: `anet_to_vas_workflow`, `troubleshoot_vas_smb`

"""High-level migration and integration guidance."""

PRODUCT_INTENT = """
This MCP helps draft **blueprints/guides** and **concrete code-change suggestions** for modifying
an existing Authorize.Net integration or building a new VAS SMB integration. It is a
**docs/migration/guidance** product — not a live transaction executor.
""".strip()

OVERVIEW = """
# ANET → VAS SMB integration overview

Authorize.Net merchants and partners move from legacy XML/SOAP (AIM, CIM, ARB, etc.)
to Visa Acceptance Solutions for SMB REST APIs (Payments, TMS, TSS, Invoicing, Pay by Link, RBS,
Unified Checkout, Microform).

## Product intent

This MCP helps draft **blueprints/guides** and **concrete code-change suggestions** for modifying
an existing Authorize.Net integration or building a new VAS SMB integration. It is a
**docs/migration/guidance** product — not a live transaction executor.

## Environments

Authorize.Net XML API hosts (legacy / dual-run only):

- **ANET production** — `https://api.authorize.net/xml/v1/request.api`
- **ANET sandbox** — `https://apitest.authorize.net/xml/v1/request.api`

VAS SMB REST hosts (destination):

- **VAS CAS / sandbox** — `https://apitest.visaacceptance.com`
- **VAS production** — `https://api.visaacceptance.com`

The hostname prefix `apitest` is shared. Authorize.Net sandbox is `apitest.authorize.net`. VAS CAS is `apitest.visaacceptance.com`. Do not point ANET XML at a VAS or CyberSource host, and do not point VAS REST at an Authorize.Net host.
Use separate REST keys per VAS environment.

## Integration styles

- **Hosted** — Unified Checkout, Flex, Pay by Link, Invoicing
- **Custom** — direct REST Payments / TMS / RBS / TSS from your backend

## Locked product mappings (Adam)

| ANET | VAS |
|------|-----|
| SIM, DPM | Unified Checkout or Flex |
| AIM, ANET API (XML, JSON, SOAP) | Direct custom API REST |
| Invoicing | Invoicing |
| Simple Checkout | Pay by Link |
| Relay Response | Unified Checkout or Flex and/or Webhooks |
| Silent Post | Webhooks |

Call `get_product_mapping_table` or `map_anet_concept` for destination plus pick rules, retired ANET fields, replacements, JWT/HTTP Signature notes, sandbox/CAS vs production, hosted vs custom hints, and `@visaacceptance/mcp` non-duplication.

## Recommended assistant workflow (required)

1. Call `get_product_mapping_table` / `map_anet_concept` for locked ANET → VAS products.
2. Call `get_field_map` for ANET fields → VAS fields (include CIM when profiles exist).
3. Call `get_integration_flow` for the destination path on sandbox/CAS or production.
4. Call `get_auth_guidance` for **both** JWT and HTTP Signature (headers, digest, clock skew, 401 causes).
5. Call `get_api_sample` for placeholder request/response shapes.
6. Call `draft_integration_blueprint` (`path_mode=modify_existing` or `build_new`).
7. Call `suggest_code_changes` for file-level edits.
8. Call `troubleshoot_integration` when a symptom is known (host, auth, webhook, expiry, Flex vs UC).
9. Call `get_migration_checklist` before production cutover.

Do not skip mapping. Always map → field map/flow → blueprint → code changes.

## Related official MCP / toolkit options

- CyberSource Developer MCP (docs/codegen): `cybersource-developer-mcp` on PyPI
- Visa Acceptance Agent Toolkit MCP (live invoices / pay-by-link): `@visaacceptance/mcp` via npx
""".strip()

ENVIRONMENT_GUIDE = """
Support **both** sandbox/CAS and production. Always externalize the VAS host with
`VAS_SMB_RUN_ENVIRONMENT` and never reuse keys across environments.

- ANET production: `https://api.authorize.net/xml/v1/request.api`
- ANET sandbox: `https://apitest.authorize.net/xml/v1/request.api`
- VAS CAS / sandbox: `https://apitest.visaacceptance.com`
- VAS production: `https://api.visaacceptance.com`

`apitest` is a shared hostname prefix, not a VAS-only alias.
""".strip()

STYLE_GUIDE = """
Cover **hosted** (browser/Visa-hosted capture) and **custom** (server-signed REST) paths.
Pick hosted to reduce PCI scope; pick custom when you already own server-side card/token flows.
""".strip()

PRODUCT_MAPPING_TABLE = """
| ANET | VAS |
|------|-----|
| SIM, DPM (legacy hosted / direct post) | Unified Checkout or Flex |
| AIM, ANET API (XML, JSON, SOAP / createTransactionRequest) | Direct custom API REST |
| Invoicing (Merchant Interface) | Invoicing (SMB Portal + API) |
| Simple Checkout / Payment Button | Pay by Link |
| Relay Response | Unified Checkout or Flex and/or Webhooks |
| Silent Post | Webhooks |

Naming and path detail strengthened from `adthomps/acceptance-journey-compass` (`src/lib/migration/content.ts`); locked targets above win if compass lists alternatives.
""".strip()

MIGRATION_CHECKLIST = """
# Migration checklist

1. Inventory ANET products in use (SIM, DPM, AIM, ANET API XML/JSON/SOAP, Invoicing, Simple Checkout, Relay Response, Silent Post, CIM, ARB, …).
2. Apply locked mappings: SIM/DPM→UC|Flex; AIM/ANET API→custom REST; Invoicing→Invoicing; Simple Checkout→Pay by Link; Relay Response→UC|Flex and/or Webhooks; Silent Post→Webhooks.
3. Choose style: hosted vs custom (or hybrid).
4. Create VAS SMB **sandbox/CAS** org and REST keys (Shared Secret and/or Certificate).
5. Map auth: API Login/Transaction Key → Merchant ID + Key ID + Secret **and/or** P12 (JWT).
6. Draft blueprint via MCP (`draft_integration_blueprint`) and apply `suggest_code_changes`.
7. Replace custom payment flows with `/pts/v2/payments` (or hosted UC/Flex/Pay by Link/Invoicing as mapped).
8. Replace CIM with TMS; ARB with `/rbs/v1` where used.
9. Dual-run sandbox tests, then create **production** keys and cut over hosts/secrets.
10. Schedule JWT + MLE work ahead of platform deadlines (even if POC started on HTTP Signature).
""".strip()

CHECKLIST_MODIFY_EXISTING = """
# Path: modify existing ANET integration

1. Inventory live ANET products, redirect URLs, Silent Post, CIM ids, and jobs that read `transId`.
2. Map fields with `get_field_map` before rewriting adapters.
3. Keep ANET running behind a feature flag until VAS sandbox parity (sale, capture, refund, void, webhook).
4. Dual-write payment ids during dual-run; do not delete ANET `transId` until production cutover is proven.
5. Replace browser form posts and Silent Post URLs last, after server REST auth works on sandbox/CAS.
""".strip()

CHECKLIST_BUILD_NEW = """
# Path: build a new VAS SMB integration

1. Choose hosted vs custom from locked mappings even for greenfield (UC/Flex vs custom REST vs Pay by Link/Invoicing).
2. Stand up VAS sandbox/CAS keys and `VAS_SMB_RUN_ENVIRONMENT=https://apitest.visaacceptance.com` first. Do not use an Authorize.Net host for VAS REST.
3. Implement JWT (preferred) or HTTP Signature with one signed HTTP client.
4. Follow the destination flow (`get_integration_flow`) and placeholder samples (`get_api_sample`).
5. Add webhook verification before any production order-fulfillment job.
""".strip()

CHECKLIST_CUTOVER = """
# Sandbox-then-production cutover

1. Prove the full VAS flow on CAS host `https://apitest.visaacceptance.com` with sandbox keys, test PANs, and a reachable sandbox webhook URL.
2. Create production REST keys / P12. Never reuse sandbox secrets or P12 on VAS production host `https://api.visaacceptance.com`.
Dual-run ANET XML stays on `https://apitest.authorize.net/xml/v1/request.api` (sandbox) or `https://api.authorize.net/xml/v1/request.api` (production) until cutover.
3. Cut over host, keys, UC/Flex `targetOrigins`, webhook URL, and Pay by Link/Invoicing URLs together.
4. Disable ANET Silent Post / Relay URLs only after VAS webhooks verify in production.
5. Monitor 401s (clock, digest, host) and capture-context expiry on the first production day.
""".strip()

WORKFLOW_PROMPT = """
You are integrating Authorize.Net → Visa Acceptance Solutions SMB using the `anet-vas-smb-mcp` tools.

Required tool order:
1. `map_anet_concept` (and `get_product_mapping_table` if the product set is unclear)
2. `get_field_map`
3. `get_integration_flow`
4. `get_auth_guidance` for JWT and HTTP Signature
5. `get_api_sample`
6. `draft_integration_blueprint` with path_mode modify_existing or build_new
7. `suggest_code_changes`
8. `get_migration_checklist`

Rules:
- Guidance only. Do not invent charges or secrets.
- Keep locked destinations.
- Pay by Link and Invoicing live tools stay on `@visaacceptance/mcp`.
- Cover VAS CAS (`https://apitest.visaacceptance.com`) then VAS production (`https://api.visaacceptance.com`).
- ANET XML hosts stay separate: sandbox `https://apitest.authorize.net/xml/v1/request.api`, production `https://api.authorize.net/xml/v1/request.api`.
- Do not treat `apitest` as a VAS-only alias.
""".strip()

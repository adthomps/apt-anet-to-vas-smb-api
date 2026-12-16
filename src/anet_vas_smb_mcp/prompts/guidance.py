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

- **Sandbox / CAS (test)** — e.g. `https://apitest.visaacceptance.com`
- **Production / live** — e.g. `https://api.visaacceptance.com`
Use separate REST keys per environment.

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

## Recommended assistant workflow

1. Call `get_product_mapping_table` / `map_anet_concept` for locked ANET → VAS products.
2. Call `list_blueprints` or `draft_integration_blueprint` (hosted|custom, sandbox|production).
3. Call `suggest_code_changes` for file-level change guidance.
4. Call `get_auth_guidance` for **both** JWT and HTTP Signature.
5. Call `get_code_template` for placeholder sketches (env names only).
6. Call `get_migration_checklist` before production cutover.

## Related official MCP / toolkit options

- CyberSource Developer MCP (docs/codegen): `cybersource-developer-mcp` on PyPI
- Visa Acceptance Agent Toolkit MCP (live invoices / pay-by-link): `@visaacceptance/mcp` via npx
""".strip()

ENVIRONMENT_GUIDE = """
Support **both** sandbox/CAS and production. Always externalize the host with
`VAS_SMB_RUN_ENVIRONMENT` and never reuse keys across environments.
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

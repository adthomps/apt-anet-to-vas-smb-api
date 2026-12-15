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

- **Hosted** — Unified Checkout, Microform, Pay by Link, Invoicing
- **Custom** — direct REST Payments / TMS / RBS / TSS from your backend

## Recommended assistant workflow

1. Call `list_blueprints` or `draft_integration_blueprint` (hosted|custom, sandbox|production).
2. Call `suggest_code_changes` for file-level change guidance.
3. Call `map_anet_concept` for each legacy ANET feature still in the stack.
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

MIGRATION_CHECKLIST = """
# Migration checklist

1. Inventory ANET APIs in use (AIM/XML, CIM, ARB, Accept.js, SIM, webhooks/reporting).
2. Choose style: hosted vs custom (or hybrid).
3. Create VAS SMB **sandbox/CAS** org and REST keys (Shared Secret and/or Certificate).
4. Map auth: API Login/Transaction Key → Merchant ID + Key ID + Secret **and/or** P12 (JWT).
5. Draft blueprint via MCP (`draft_integration_blueprint`) and apply `suggest_code_changes`.
6. Replace payment create/capture/refund/void with `/pts/v2/payments` family (custom) or UC/Microform/links (hosted).
7. Replace CIM with TMS; ARB with `/rbs/v1` where used.
8. Add partner `solutionId` if you are an ISV/tech partner.
9. Dual-run sandbox tests, then create **production** keys and cut over hosts/secrets.
10. Schedule JWT + MLE work ahead of platform deadlines (even if POC started on HTTP Signature).
""".strip()

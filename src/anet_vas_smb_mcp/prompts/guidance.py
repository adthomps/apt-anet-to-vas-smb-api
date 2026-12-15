"""High-level migration and integration guidance."""

OVERVIEW = """
# ANET → VAS SMB integration overview

Authorize.Net merchants and partners move from legacy XML/SOAP (AIM, CIM, ARB, etc.)
to Visa Acceptance Solutions for SMB REST APIs (Payments, TMS, TSS, Invoicing, Pay by Link, RBS).

## Recommended assistant workflow

1. Call `list_vas_smb_apis` to discover product surfaces.
2. Call `map_anet_concept` for each legacy ANET feature in the merchant stack.
3. Call `get_auth_guidance` and choose JWT for new work.
4. Call `get_code_template` for a placeholder integration sketch.
5. Only after credentials are configured, use live tools (when enabled).

## Related official MCP / toolkit options

- CyberSource Developer MCP (docs/codegen): `cybersource-developer-mcp` on PyPI
- Visa Acceptance Agent Toolkit MCP (live invoices / pay-by-link): `@visaacceptance/mcp` via npx
""".strip()

MIGRATION_CHECKLIST = """
# Migration checklist

1. Inventory ANET APIs in use (AIM/XML, CIM, ARB, Accept.js, webhooks/reporting).
2. Create VAS SMB sandbox org and REST keys (Shared Secret or Certificate).
3. Map auth: API Login/Transaction Key → Merchant ID + Key ID + Secret or P12.
4. Replace payment create/capture/refund/void with `/pts/v2/payments` family.
5. Replace CIM with TMS customers / instruments / tokens.
6. Replace ARB with `/rbs/v1` plans and subscriptions.
7. Update hosted capture to Microform or Unified Checkout as appropriate.
8. Add partner `solutionId` if you are an ISV/tech partner.
9. Schedule JWT + MLE work ahead of platform deadlines.
10. Dual-run sandbox tests, then cut over production keys.
""".strip()

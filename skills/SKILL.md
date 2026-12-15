---
name: anet-vas-smb-best-practices
description: Best practices for migrating Authorize.Net integrations to Visa Acceptance Solutions for SMB REST APIs, including auth, MLE deadlines, and partner solutionId.
---

# ANET → VAS SMB best practices

## When to use

Use this skill when helping with Authorize.Net (ANET) migration to Visa Acceptance Solutions for SMB, VAS REST keys, JWT vs HTTP Signature, partner boarding, or MCP tool selection.

## Guidance

1. Prefer **JWT (certificate)** for new integrations; plan HTTP Signature retirement by **September 2026**.
2. Enable **Message Level Encryption (MLE)** ahead of the **March 1, 2027** mandate.
3. Map features before coding: AIM→`/pts/v2/payments`, CIM→TMS, ARB→`/rbs/v1`, Accept.js→Microform/UC.
4. Create keys in Business Center → Settings → Integrations; store secrets outside source control.
5. Partners must send `clientReferenceInformation.partner.solutionId` and target the transacting MID.
6. Prefer this project's MCP docs tools first; use official `@visaacceptance/mcp` for live invoice/pay-by-link if needed.
7. Never ask the model to invent credentials; use env placeholders only.

## Related MCP tools

- `get_integration_overview`
- `list_vas_smb_apis`
- `map_anet_concept`
- `get_auth_guidance`
- `get_migration_checklist`
- `get_code_template`
- `check_credential_status`

"""High-level move and integration guidance."""

PRODUCT_INTENT = """
This MCP helps draft **blueprints/guides** and **concrete code-change suggestions** for modifying
an existing Authorize.Net integration or building a new VAS SMB integration. It is a
**docs/move/guidance** product — not a live transaction executor.
""".strip()

OVERVIEW = """
# Authorize.Net → VAS SMB move overview

Authorize.Net merchants and partners move from AIM, ANET API XML or JSON, and SOAP ARB/CIM
to Visa Acceptance Solutions for SMB REST APIs (Payments, TMS, TSS, Invoicing, Pay by Link, RBS,
Unified Checkout). Flex is referenced only when there is no other option.

This guide is for moving from Authorize.Net to VAS. There is no dual run. Authentication is JWT only.
Boarding and account setup are separate and are not part of this guide.

## Product intent

This MCP helps draft **blueprints/guides** and **concrete code-change suggestions** for modifying
an existing Authorize.Net integration or building a new VAS SMB integration. It is a
**docs/move/guidance** product — not a live transaction executor.

## Environments

Call the environments **Production** and **Sandbox**. Do not lead with CAS.

Authorize.Net XML API hosts (the integration being replaced):

- **ANET Production** — `https://api.authorize.net/xml/v1/request.api`
- **ANET Sandbox** — `https://apitest.authorize.net/xml/v1/request.api`

VAS SMB REST hosts (destination):

- **VAS Sandbox** — `https://apitest.visaacceptance.com`
- **VAS Production** — `https://api.visaacceptance.com`

VAS SMB portals:

- **Sandbox** — `https://cte.acceptance.visa.com/`
- **Production** — `https://acceptance.visa.com/`

The hostname prefix `apitest` is shared. Authorize.Net Sandbox is `apitest.authorize.net`. VAS Sandbox is `apitest.visaacceptance.com`. Do not point ANET XML at a VAS host, and do not point VAS REST at an Authorize.Net host.
Use separate REST keys per VAS environment.
API hosts and portal URLs are different. Do not send SMB users to Business Center URLs.

## Integration styles

- **Hosted** — Unified Checkout first, then Pay by Link or Invoicing. Reference Flex only when there is no other option.
- **Custom** — direct REST Payments / TMS / RBS / TSS from your backend

## Locked product mappings

| ANET | VAS |
|------|-----|
| SIM, DPM | Unified Checkout |
| AIM, ANET API (XML or JSON) | Direct custom API REST |
| SOAP ARB or CIM | Subscriptions or TMS |
| Invoicing | Invoicing |
| Simple Checkout | Pay by Link |
| Relay Response | Unified Checkout and/or Webhooks |
| Silent Post | Webhooks |

Additional products follow the current integration: Payments, Reporting, ACH/eCheck, Apple Pay, Google Pay, PayPal, 3DS/Payer Auth, AVS, and CVV. Hosted checkout goes to Unified Checkout. A direct API goes to the matching REST path. AVS and CVV stay on that card-payment path.

Call `get_product_mapping_table` or `map_anet_concept` for destination plus pick rules, retired ANET fields, replacements, JWT notes, Sandbox vs Production, hosted vs custom hints, and `@visaacceptance/mcp` non-duplication.

## Recommended assistant workflow (required)

1. Call `get_guidance_identity`. Quote the auth paragraph. Refuse to start when gather-to-check tools are missing or the auth paragraph is stale. Connect one current `anet-vas-smb-mcp` server before gather.
2. Call `inventory_anet_integration` with source excerpts, or `gather_anet_excerpts` for a local path or public GitHub URL that feeds the same excerpt inventory path. Do not start from an earlier notes file. Then call `write_discovery_report` for the audience the user named.
3. When tools cannot identify the integration or solution, ask the questionnaire the inventory returned. Wait. Label every answer as a user claim, not a code signal. Then call `map_anet_concept`, and `get_product_mapping_table` when the product set is unclear. Do not assume SIM while the product is unidentified.
4. Ask every open question the inventory and the locked rules did not answer. Language and JWT form (`p12`, `shared_secret`, or `rest_sdk`) must be answered before coding tools. A sample, a usual option, and silence are not answers. Do not assume Python. When CIM or ARB is detected, the user must acknowledge that existing profiles/subscriptions need the official PCI-compliant data transfer.
5. Call `draft_move_plan` (the older name `draft_migration_plan` still works) with those answers. Do not treat the replacement as ready while a build question is unanswered. A destination argument is not evidence when no source was passed and the product is unidentified.
6. Call lookup tools when the destination needs them: `get_field_map`, `get_integration_flow`, `get_auth_guidance`, `get_host_inventory`, `get_response_code_guide`, `get_catalog_endpoint`, and `get_api_sample`.
7. Call `get_code_template` for the coding start only after the required start answers are known. A hosted or card-on-page start uses `uc_session`, not `basic_payment`. A Flex lock uses `flex_session`. When JWT form is `rest_sdk`, follow official REST Client SDK pointers from `get_auth_guidance`.
8. Call `draft_integration_blueprint` and `suggest_code_changes` with the same answers. Those tools ask or refuse while language or JWT form stay open.
9. Optionally call `propose_file_writes` in dry-run after required answers. Never auto-write the merchant tree. `apply_file_writes` writes only after the developer opts in and confirms the listed files and root.
10. Call `check_replacement` after the client writes the replacement. CIM/ARB acknowledgment is required before that check can pass when those companions were detected.
11. Call `get_compile_test_commands` for host-run compile/test commands and expected outcomes only. This MCP does not run them and does not send a payment.
12. Call `troubleshoot_integration` when a symptom is known.
13. Call `get_move_checklist` (older name `get_migration_checklist`) only before Production cutover. Pass `audience` merchant_owner or sales_engineer for the plain-language checklist.

Do not skip inventory or mapping. Quote the auth paragraph, the session field list, the Sandbox host, and the decline status `DECLINED`. If a required tool is missing, stop. Do not fill the gap from memory.

## Related official MCP / toolkit options

- CyberSource Developer MCP (docs/codegen): `cybersource-developer-mcp` on PyPI
- Visa Acceptance Agent Toolkit MCP (live invoices / pay-by-link): `@visaacceptance/mcp` via npx
""".strip()

ENVIRONMENT_GUIDE = """
Support **Sandbox** and **Production**. Always externalize the VAS host with
`VAS_SMB_RUN_ENVIRONMENT` and never reuse keys across environments.

- ANET Production: `https://api.authorize.net/xml/v1/request.api`
- ANET Sandbox: `https://apitest.authorize.net/xml/v1/request.api`
- VAS Sandbox: `https://apitest.visaacceptance.com`
- VAS Production: `https://api.visaacceptance.com`
- VAS SMB Sandbox portal: `https://cte.acceptance.visa.com/`
- VAS SMB Production portal: `https://acceptance.visa.com/`

`apitest` is a shared hostname prefix, not a VAS-only alias.
There is no dual run. Call this environment Sandbox; do not lead with CAS.
""".strip()

STYLE_GUIDE = """
Cover **hosted** (browser/Visa-hosted capture) and **custom** (server-signed REST) paths.
Hosted checkout goes to Unified Checkout. A direct API goes to the matching REST path.
Reference Flex only when there is no other option.
""".strip()

PRODUCT_MAPPING_TABLE = """
| ANET | VAS |
|------|-----|
| SIM, DPM (legacy hosted / direct post) | Unified Checkout |
| AIM, ANET API (XML or JSON / createTransactionRequest) | Direct custom API REST |
| SOAP ARB or CIM | Subscriptions or TMS |
| Invoicing (Merchant Interface) | Invoicing (SMB Portal + API) |
| Simple Checkout / Payment Button | Pay by Link |
| Relay Response | Unified Checkout and/or Webhooks |
| Silent Post | Webhooks |

Naming and path detail strengthened from `adthomps/acceptance-journey-compass` (`src/lib/migration/content.ts`); locked targets above win if compass lists alternatives.
Unified Checkout is the locked hosted and card-on-page destination. Flex only when Unified Checkout cannot do the job shown in the code. Do not ask the merchant to pick destination.
""".strip()

MIGRATION_CHECKLIST = """
# Move checklist

1. Inventory ANET products in use (SIM, DPM, AIM, ANET API XML or JSON, SOAP for ARB or CIM, Invoicing, Simple Checkout, Relay Response, Silent Post, CIM, ARB, Reporting, ACH/eCheck, Apple Pay, Google Pay, PayPal, 3DS/Payer Auth, AVS, CVV, webhooks).
2. Apply locked mappings: SIM/DPM→Unified Checkout; AIM/ANET API→custom REST; Invoicing→Invoicing; Simple Checkout→Pay by Link; Relay Response→Unified Checkout and/or Webhooks; Silent Post→Webhooks. Flex only when Unified Checkout cannot do the job shown in the code. Additional products follow the current integration. Do not ask the merchant to pick destination.
3. Choose style: hosted vs custom (or hybrid). Hosted checkout goes to Unified Checkout first.
4. Create VAS SMB **Sandbox** REST keys for JWT: P12 certificate, shared secret key pair, or REST Client SDK.
5. None of the ANET credentials carry over. Map API Login/Transaction Key to Merchant ID + Key ID + JWT.
6. Draft blueprint via MCP (`draft_integration_blueprint`) and apply `suggest_code_changes`.
7. Replace custom payment flows with `/pts/v2/payments` (or hosted Unified Checkout / Pay by Link / Invoicing as mapped). Direct eCheck debit uses that same path on the locked VAS hosts, with `paymentType.name` `check`.
8. Warn that existing CIM profiles and ARB subscriptions need the official PCI-compliant data transfer. Do not invent those steps. New CIM work uses customer-scoped TMS payment instruments. New ARB work uses `/rbs/v1`.
9. Move Silent Post, Relay Response, and existing ANET webhooks to VAS Webhooks. Use official event names only.
10. Sandbox tests follow the Visa Acceptance response-code page. The payment decline status is `DECLINED`. Then create **Production** keys and cut over hosts and secrets.
11. Finish the JWT and MLE update by March 2027. Treat Optional request and response MLE as required.
""".strip()

CHECKLIST_MODIFY_EXISTING = """
# Path: modify existing ANET integration

1. Inventory live ANET products, redirect URLs, Silent Post, CIM ids, ARB subscriptions, and jobs that read `transId`.
2. Map fields with `get_field_map` before rewriting adapters.
3. This is a move from ANET to VAS. There is no dual run.
4. Store VAS payment ids. Do not treat ANET `transId` as the VAS follow-up id.
5. Replace browser form posts and Silent Post URLs after server REST JWT auth works on Sandbox.
6. Existing CIM profiles and ARB subscriptions need the official PCI-compliant data transfer to continue. This guide does not invent those steps.
""".strip()

CHECKLIST_BUILD_NEW = """
# Path: build a new VAS SMB integration

1. Choose hosted vs custom from locked mappings even for greenfield (Unified Checkout vs custom REST vs Pay by Link/Invoicing). Reference Flex only when there is no other option.
2. Stand up VAS Sandbox keys and `VAS_SMB_RUN_ENVIRONMENT=https://apitest.visaacceptance.com` first. Do not use an Authorize.Net host for VAS REST.
3. Implement JWT with one signed HTTP client. Forms: P12 certificate, shared secret key pair, or REST Client SDK.
4. Follow the destination flow (`get_integration_flow`) and placeholder samples (`get_api_sample`).
5. Add webhook verification before any Production order-fulfillment job.
""".strip()

CHECKLIST_CUTOVER = """
# Sandbox-then-production cutover

1. Prove the full VAS flow on Sandbox host `https://apitest.visaacceptance.com` with Sandbox keys, test outcomes from the response-code page, and a reachable Sandbox webhook URL.
2. Create Production REST keys / P12 or shared secret key pair. Never reuse Sandbox secrets on VAS Production host `https://api.visaacceptance.com`.
3. ANET XML stays on `https://apitest.authorize.net/xml/v1/request.api` (Sandbox) or `https://api.authorize.net/xml/v1/request.api` (Production) while the old integration is being replaced. There is no dual run.
4. Cut over host, keys, UC `targetOrigins`, webhook URL, and Pay by Link/Invoicing URLs together.
5. Disable ANET Silent Post / Relay URLs after VAS webhooks verify in Production.
6. Monitor 401s (JWT `iat`/`exp`, digest claim, host) and capture-context expiry on the first Production day.
""".strip()

WORKFLOW_PROMPT = """
You are integrating Authorize.Net → Visa Acceptance Solutions SMB (a move onto the Cybersource platform) using the `anet-vas-smb-mcp` tools.

Required tool order:
1. `get_guidance_identity`. Quote the auth paragraph. Refuse to start when gather-to-check tools are missing or the auth paragraph is stale. Connect one current `anet-vas-smb-mcp` server before gather.
2. `inventory_anet_integration` with source excerpts, or `gather_anet_excerpts` for a local path or public GitHub URL that feeds the same excerpt inventory path. Read the page, the server route, and the payment fields. When the user named no folder or repository, call `gather_anet_excerpts` with no source: it asks the user. Never guess a target.
   Then `write_discovery_report` for the audience the user named (merchant_developer by default). When the inventory shows a platform plugin, the move is a plugin swap: point to the VAS SMB replacement it names.
3. When tools cannot identify the integration or solution, ask the questionnaire the inventory returned. Wait. Those answers are user claims, not code signals.
4. Ask the open questions the inventory and the locked rules did not answer. Language and JWT form (`p12`, `shared_secret`, or `rest_sdk`) must be answered before coding tools. Do not assume Python. When CIM or ARB is detected, require `cim_arb_manual_move_ack`. Offer the optional enhancements from `suggest_enhancements` and record which ones the merchant wants now, later, or not at all.
5. `map_anet_concept` (and `get_product_mapping_table` if the product set is unclear). Do not assume SIM while the product is unidentified.
6. `draft_migration_plan` with those answers
7. `get_field_map`
8. `get_integration_flow` for the locked destination on Sandbox
9. `get_auth_guidance` for the chosen JWT form
10. `get_host_inventory`
11. `get_response_code_guide`
12. `get_catalog_endpoint` for field detail and per-endpoint MLE on a named catalog path
13. `get_api_sample` for the destination sample, and `payment_token` when the server must complete the sale
14. `get_code_template` for the coding start only after the required start answers are known. A Flex lock uses `flex_session`. When JWT form is `rest_sdk`, use official REST Client SDK pointers from `get_auth_guidance`
15. `suggest_code_changes` for that scope, using the same answers. Coding tools ask or refuse while required start answers stay open
16. Optional `propose_file_writes` in dry-run after required answers. Never auto-write the merchant tree. `apply_file_writes` writes only after the developer opts in.
17. `check_replacement` after the client writes the replacement
18. `get_compile_test_commands` for host-run commands and expected outcomes only
19. `get_migration_checklist` only before production

Rules:
- Guidance only. Do not invent charges or secrets. No full unattended autonomy mode.
- The router skill owns tool order and required asks. Unanswered asks win over silent defaults.
- Keep locked destinations. Do not ask the merchant to pick destination. If two tool results disagree, stop and show both. Do not ask the user to resolve a lock. Do not continue to catalog, sample, or plan until inventory is internally consistent. Additional products follow the current integration.
- The connected MCP owns destination, JWT claims, MLE, hosts, and open questions. Official pages may be cited. Web search and another demo's auth method are not fallbacks.
- Use only what the inventory found and what the user answered. Do not assume a sample amount, currency, country, locale, clientVersion, origin, payment type, language, or JWT form.
- An unanswered choice stays open. Silence is not a no.
- When JWT form is REST Client SDK, point at official Visa Acceptance / CyberSource REST Client SDKs. Do not download SDKs from this MCP.
- Secret paths stay refused. CIM/ARB migration files are not invented. Compile/test help is commands only.
- Pay by Link and Invoicing live tools stay on `@visaacceptance/mcp`.
- Cover VAS Sandbox (`https://apitest.visaacceptance.com`) then VAS Production (`https://api.visaacceptance.com`).
- ANET XML hosts stay separate: Sandbox `https://apitest.authorize.net/xml/v1/request.api`, Production `https://api.authorize.net/xml/v1/request.api`.
- Do not treat `apitest` as a VAS-only alias.
- Authentication is JWT only. Ask which JWT form to use: P12 certificate, shared secret key pair, or REST Client SDK.
- Quote the auth paragraph, the session field list, the Sandbox host, and decline status DECLINED.
- There is no dual run. New payments never go to Authorize.Net. Payments taken on Authorize.Net before cutover are still refunded, voided, or captured on Authorize.Net; a refund/void-only path stays until that refund window closes (`anet_legacy_refund_path`).
- Existing CIM profiles and ARB subscriptions need the official PCI-compliant data transfer. The code and system changes for TMS and Subscriptions stay in scope.
- Build only on the VAS SMB package. A need outside it is marked confirm entitlement.
- Call this a move from Authorize.Net to VAS SMB, not a migration.
""".strip()

---
name: anet-to-vas-smb-move
description: Use this skill when the user is moving Authorize.Net SIM, DPM, Accept Hosted, Accept.js, Accept UI, AIM, ANET API XML or JSON, SOAP ARB or CIM, Simple Checkout, Invoicing, Relay Response, Silent Post, CIM, ARB, reporting, ACH, wallets, PayPal, 3-D Secure, AVS, or CVV to Visa Acceptance Solutions SMB, or when they ask for a blueprint, field map, JWT setup, or replacement check for that move. Trigger phrases include Authorize.Net, ANET, x_fp_hash, createTransactionRequest, Accept.js, and Unified Checkout migration.
keywords:
  - authorize-net
  - vas-smb
  - unified-checkout
  - jwt
  - move
---

# Authorize.Net to VAS SMB move

Load this skill when the request matches the description. Then follow the procedure below. Catalog facts stay in the MCP tools.

This is a move from Authorize.Net (ANET) to Visa Acceptance Solutions SMB (VAS SMB), which runs on the Cybersource platform. Call it a move, not a migration. Build only on the VAS SMB package: Virtual Terminal, Reports, Search, REST API, Unified Checkout, Flex, TMS, Subscriptions, Invoicing, Pay by Link, FME, 3DS / Payer Authentication, Webhooks, and MLE. A need outside the package is marked confirm entitlement.

## Guidance only

This MCP drafts maps, plans, samples, and code-change notes. It makes no authenticated VAS call and does not send a payment. The assistant does not drive the browser or place a Sandbox transaction. The developer proves Sandbox JWT keys and runs the live Sandbox check.

## Required tool order

Call the tools in this order. Do not draft a replacement from memory.

1. `get_guidance_identity`. Quote the auth paragraph. Refuse to start the migration when gather-to-check tools are missing or the auth paragraph is stale. Connect one current `anet-vas-smb-mcp` server before gather.
2. `inventory_anet_integration` with source excerpts, or `gather_anet_excerpts` for a local path or public GitHub URL that feeds the same excerpt inventory path. Read the page, the server route, and the payment fields. A folder name or a client hint is not enough. Secret paths stay refused. Do not gather until one current server is connected.
   When the user named no folder or repository, call `gather_anet_excerpts` with no source. It checks the workspace roots and asks the user. Never guess a target.
   Then call `write_discovery_report` for the audience the user named: merchant_developer (default), isv_developer, sales_engineer, merchant_owner, or support. Everyday names ("Sales Engineer", "owner", "dev", "ISV", "support agent") map to those ids. `merchant_owner` gets a plain-language report and `sales_engineer` a scoping sheet; both can be shared as-is. For a Virtual Terminal or Invoicing merchant with little or no code, pass `hint` ("Virtual Terminal", "Invoicing"). When the inventory shows a platform plugin, open `references/platform-plugins.md`.
3. When tools cannot identify the integration or solution, ask the questionnaire inventory returned. Wait. Label every answer as a user claim, not a code signal. Do not ask the merchant to pick a locked destination. Then call `map_anet_concept`, and `get_product_mapping_table` when the product set is unclear. Do not next-call `SIM` while the product is unidentified.
4. Ask the open questions the inventory returned, and wait. Ask the "Needed to start" group first; the "Needed before go-live" group can wait until before Production. When CIM or ARB is detected, require acknowledgment that existing profiles and subscriptions need the official PCI-compliant data transfer (code cannot move them; the TMS and Subscriptions code changes stay in scope). Open `references/cutover.md`. Offer the optional enhancements from `suggest_enhancements` (see `references/enhancements.md`) and record what the merchant opts into.
5. `draft_move_plan` (older name `draft_migration_plan`) with those answers. The plan has one section per workstream found in the code: `checkout` (Unified Checkout), `server_charge` (`POST /pts/v2/payments`), `cim_to_tms`, `arb_to_subscriptions` (stop ARB only after the Subscriptions schedule is live), `webhooks` (VAS webhooks with `v-c-signature`), `reporting` (related VAS reporting REST, one confirmed path per shown method), `anet_refund_only` (refund/void/capture of pre-cutover Authorize.Net payments stays on Authorize.Net until the last refund window closes), and `plugin_swap` (install the replacement plugin, enter VAS SMB credentials, keep the old plugin for refunds only; no code questions and no replacement-check gate). Each section lists what changes, the scanned files and lines, catalog endpoints, its own open questions, and its Sandbox checks. Work through every section; do not stop at the first product. A destination argument is not evidence when no source was passed and the product is unidentified.
6. Call lookup tools when the destination needs them: `get_field_map`, `get_integration_flow` for the locked destination on Sandbox, `get_auth_guidance` for the chosen JWT form, `get_host_inventory`, `get_response_code_guide`, `get_catalog_endpoint` for field detail and per-endpoint MLE, and `get_api_sample` for the destination sample. After the developer creates Sandbox keys, they prove those keys with their own code, the official REST Client SDK, or `scripts/verify_sandbox_credentials.py --confirm yes`. This MCP makes no authenticated VAS call and never sends a payment.
7. `get_code_template` for the coding start only after the required answers are present. When source files show a hosted or card-on-page product, the default coding start is `uc_session`.
8. `draft_integration_blueprint` and `suggest_code_changes` with the same answers.
9. Optional `propose_file_writes` in dry-run after required answers. Never auto-write the merchant tree. `apply_file_writes` writes only after the developer opts in and confirms the listed files and root. Do not invent CIM/ARB migration files.
10. After the client writes the replacement, `check_replacement`. That check cannot pass while the CIM/ARB acknowledgment is unanswered.
11. `get_compile_test_commands` for host-run compile/test commands and expected outcomes only. This MCP does not run them and does not send a payment.
12. `get_move_checklist` (older name `get_migration_checklist`) only before Production. Pass `audience` merchant_owner or sales_engineer for the plain-language checklist.

On a connected client, the prompt `anet_to_vas_workflow` is the callable sequence. This skill quotes that order. When the prompt order changes, this order changes with it.

## Ask and wait

This skill owns the required asks and the tool order. Unanswered asks win over silent tool defaults.

Ask the questions `inventory_anet_integration` returned. This skill does not keep its own question list beyond the gates below.

Before `get_code_template`, `suggest_code_changes`, `propose_file_writes`, or a coding start from a plan draft:

1. Language must be answered or shown by inventory. Do not assume Python.
2. JWT form must be `p12`, `shared_secret`, or `rest_sdk`. `jwt` is not a form.
3. Required merchant values the inventory did not show stay open. Placeholders are not answers.
4. A required answer is ready only when it is a normalized value. `English` is not a locale tag. `exclude` is not a clientVersion pin. Omit clientVersion by default.

Use only what the code shows and what the user answered. A sample, a usual option, and silence are not answers. An unanswered choice stays open.

When VAS needs a value or a capability the Authorize.Net app does not show, ask and wait. Carry what the current integration already has. Question copy matches the detected product. Do not re-ask a locked destination or a carried amount, currency, country, AVS, billing, email, CVV, or secret store. AVS and CVV stay on the locked checkout path. Ask only for JWT form when the code does not show one, checkout layout, payment types beyond the current page, 3-D Secure, saved cards, and receipt email when those are not already decided, a webhook only when fulfillment cannot wait, locale, https origin or origin rule, receipt URL, and cancel URL when the code does not show them, secret store only when the scan does not show one, and CIM/ARB acknowledgment without inventing steps. Ask which JWT form to use. Do not ask whether to skip MLE, or about CIM/ARB export steps. Optional MLE is required and is not an enhancement.

When the code and the answers do not show a partner or technology-partner integration, ask. Do not add `clientReferenceInformation.partner.solutionId` because a usual partner option exists. OAuth stays out.

Keep `VAS_SMB_*` names as placeholders. Place them in the secret store the inventory showed. If the excerpts do not show that store, ask. Do not write a new secret-file layout. Do not copy `.env.example` to `.env` unless that is the store the inventory showed.

The developer may keep status and error text. Do not log the capture-context JWT, the complete-result JWT, a PAN, or a CVV.

## Official REST Client SDK

When the answered JWT form is REST Client SDK, point the merchant replacement at the official Visa Acceptance / CyberSource REST Client SDKs. Call `get_auth_guidance` with mode=`rest_sdk` after language is known.

- REST API SDKs index: https://developer.visaacceptance.com/resources/rest-api-sdks.html
- Install intro: https://developer.visaacceptance.com/docs/vas/en-us/platform/developer/all/rest/rest-getting-started/restgs-sdk-intro/restgs-sdk-install-intro.html
- SDK setup tutorial: https://docs.visaacceptance.com/experience/merchant/get-started/rest-sdk/sdk-integration/

Do not download SDKs from this MCP. Do not vendor SDK binaries. Do not ship a live version index. Language-aware package names wait for the answered language. Placeholders only — no filled SA→UC bodies or test cards. Live Pay by Link / Invoicing create stays on `@visaacceptance/mcp`.

## Locks

- JWT only, in three forms: P12 certificate, shared secret key pair, and REST Client SDK. No one form is the default. `jwt` means JWT only.
- Call `get_auth_guidance` for the form the user chose. Do not paste a signing recipe. Do not copy crypto samples.
- There is no dual run. No Authorize.Net credential carries over. Payments taken on Authorize.Net before cutover are still refunded or voided on Authorize.Net until that refund window closes (`references/cutover.md`).
- Locked destinations stay locked. Hosted and card-on-page shapes (SIM, DPM, Accept Hosted, Accept.js, Accept UI, and aliases) go to Unified Checkout. Flex only when Unified Checkout cannot do the job shown in the code. A direct API goes to the matching REST path. AIM and ANET API payments stay on Payments REST. ANET API reporting maps each shown method to the related VAS reporting REST call. Reporting-only code locks to reporting REST. Accept Customer goes to TMS REST manage of stored customers and payment instruments. SOAP CIM maps to TMS REST. SOAP ARB maps to Subscriptions REST. SOAP reporting follows the reporting REST map. Additional products follow the current integration.
- Do not ask the merchant to pick destination. The lock already names it.
- If two tool results disagree, stop and show both. Do not ask the user to resolve a lock. Do not continue to catalog, sample, or plan until inventory is internally consistent.
- Treat Optional request and response MLE as required. GET and DELETE request MLE stays N/A. Not Enabled stays Not Enabled. Name `encryptedRequest` and `encryptedResponse`. RSA is RSA-OAEP-256 only.
- Payment and Unified Checkout webhook MLE uses a separate subscription certificate.
- Do not assume merchant values. A replacement uses code findings and user answers.
- Boarding and OAuth stay out of this guide.
- Pay by Link and Invoicing live create stays on `@visaacceptance/mcp`.
- Official docs stay on https://developer.authorize.net, https://docs.visaacceptance.com/vas/experience/, and https://docs.visaacceptance.com/smb/experience/.

## Authority order

1. This skill owns tool order and required asks. Unanswered asks win over silent defaults.
2. The connected `anet-vas-smb-mcp` owns destination, JWT claims, MLE, hosts, and open questions.
3. Official pages on the three locked hubs may be cited, including when a tool marked a field unconfirmed.
4. Destination references under `references/`, as pointers after inventory names the product.

An unconfirmed field stays unconfirmed until an official page or the user settles it. Do not use a live call as the tiebreaker. This MCP must not send a payment. Web search and another demo's auth method are not fallbacks. Do not use an older demo's auth method as a template. If the connected server is missing gather-to-check tools or quotes a stale auth paragraph, refuse to start.

## Destination references

After inventory names the product, open the matching reference. Do not load every destination reference at the start.

| Open when inventory names | Reference |
| --- | --- |
| SIM, DPM, Accept Hosted, Accept.js, Accept UI, and the checkout half of Relay Response | `references/hosted-checkout.md` |
| AIM, ANET API XML or JSON, and a direct eCheck debit | `references/direct-api.md` |
| Silent Post, Authorize.Net webhooks, and Relay Response when fulfillment cannot depend on the browser return | `references/webhooks.md` |
| Accept Customer, CIM, ARB, reporting, wallets, PayPal, payer authentication, AVS, or CVV, once named | `references/companions.md` |
| Simple Checkout or Invoicing | `references/pointer-products.md` |
| A platform plugin (Adobe Commerce, OpenCart, PrestaShop, Shopify, WooCommerce, NetSuite, QuickBooks, Sage) | `references/platform-plugins.md` |
| Any product, before the plan and before Production | `references/cutover.md` |
| Any product, after the core move is mapped | `references/enhancements.md` |
| A support report or a symptom after the move (refunds, recurring billing, hosts) | `references/support.md` |

If inventory names more than one of those, open each matching reference. The companion still follows the current integration.

## Hand-off

After the client writes the replacement, call `check_replacement` with the replacement excerpts, the same answers, and `source_files`. Without `source_files`, the check cannot pass when CIM or ARB may be present. When CIM or ARB was detected, include `cim_arb_manual_move_ack`. Call `get_compile_test_commands` for host commands only. Produce a Sandbox checklist for the developer. Do not loop a live call.

When a symptom appears, use the prompt `troubleshoot_vas_smb` and `troubleshoot_integration` (support triage: `references/support.md`). Call `get_move_checklist` only before Production.

## Demo material

Demo setup stays outside this skill and outside the catalog. Sample demos live only at https://github.com/adthomps/anet-demo-samples. In-repo examples/ folders are not that demo set. If the user supplies a demo folder or that GitHub URL, pass source excerpts to inventory. Do not copy demo secrets, demo sample values, sample-demo checkout locations, or demo run steps into the replacement.

## Related MCP surfaces

- Tools named in the required order, plus `troubleshoot_integration`.
- Prompts: `anet_to_vas_workflow`, `troubleshoot_vas_smb`.
- MCP resources return this same skill text and each destination reference.

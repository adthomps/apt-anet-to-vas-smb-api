# Changelog

## Unreleased

- Audience reports: `write_discovery_report` with `merchant_owner` is now a plain-language report titled "Your move to Visa Acceptance Solutions SMB" (what changes for you, what your customers will see, what stays the same, a to-do list with the card-data transfer and refund-retention steps, a rough cutover timeline, cost of waiting, optional extras) with no product codes, file paths, or backticks. `sales_engineer` is a scoping sheet: summary line (product, workstreams, platform, size), S/M/L effort per workstream (day ranges in `config/move_catalog.json` `effort`), phases, risk register, business questions from the plan's needed-to-start and go-live questions, entitlement checks, and a decision summary; workstreams come from the plan's detector. Virtual Terminal and Invoicing use is detected from code (`createInvoice`, `sendInvoice`), an explicit `hint` ("Virtual Terminal", "Invoicing"), or docs (docs never change the code's product); portal-only merchants are sized "small (portal setup and staff training)" and nothing already in use is offered as an enhancement. Rule text for the assistant ("Do not ...", "Ask and wait", "This guide does not invent ...") is stripped from owner, sales, and support reports and moved to a "Notes for the assistant" block in developer reports. The MLE line is said once, in developer audiences only: "Message-level encryption (MLE) becomes required for these APIs on March 1, 2027; it is part of the core move, not an extra." Audience names are normalised ("Sales Engineer", "owner", "dev", "ISV", "support agent"); unknown names list the valid ids. Owner, sales, and support reports end with a share-as-is note instead of the repository-save hint.
- Move wording: new tool names `draft_move_plan` (same as `draft_migration_plan`) and `get_move_checklist` (same as `get_migration_checklist`); the old names keep working for one release and say so in their descriptions. Titles now read "# Move build plan" and "# Move checklist"; the overview reads "Authorize.Net → VAS SMB move overview". `get_move_checklist`/`get_migration_checklist` take `audience` (default developer); `merchant_owner` or `sales_engineer` returns a plain-language checklist with the official PCI-compliant data transfer and Authorize.Net refund-retention steps.
- Full move plan: `draft_migration_plan` renders one section per workstream found in the code (`checkout`, `server_charge`, `cim_to_tms`, `arb_to_subscriptions`, `webhooks`, `reporting`, `anet_refund_only`, `plugin_swap`, plus `wallets`, `payer_auth`, `virtual_terminal`, `partner_onboarding`, `invoicing` when found). Each section lists what changes, the files and lines where its signals were found, VAS endpoints from the bundled catalog, the `get_integration_flow` id and key steps, its own open questions, and its Sandbox checks. ARB cutover: stop ARB only after the Subscriptions schedule is live. Files lists real scanned paths. "Out of scope: Other products than the identified replacement" is gone. The structured block's `workstreams` now come from the plan's own detector.
- Detection: all official Authorize.Net SDKs (PHP, Node, .NET, Java, Python, Ruby) and transaction types in any case, enum constants included; environment from SDK constants and hosts; secret store from `getenv`/`$_ENV`, `process.env`, `os.environ`, `IConfiguration`/appsettings, `System.getenv`, `ENV[]` (Cloudflare bindings only with Worker code or wrangler config); webhook handlers (`X-ANET-Signature`, `net.authorize.*` events, Silent Post `x_response_code`/`x_SHA2_Hash`/`x_MD5_Hash`, relay pages); reporting-only code is `Reporting` (Reports and Transaction Search), not AIM; `getHostedPaymentPageRequest` is Accept Hosted. README/`*.md`/`*.txt` are "mentioned in docs" and never decide product or companions; comments never become checkout facts. Language comes from extensions and manifests (server majority, browser reported apart). Gather reads `.csproj`, `.cshtml`, `.razor`, `.config`, `.kt`, `.gradle`, `.phtml`, `.twig`, `.tpl`, `.liquid`, `.sql`, and `Gemfile`; server routes are listed.
- Platforms: a plugin swap needs the platform and an active Authorize.Net module; a module set to `0` is "installed but disabled"; identifiers with `_` match their family (`WC_Gateway_Authorize_Net_CIM*`); Magento Accept.js module ids name the product (core module removed in Magento 2.4); custom QuickBooks/Sage/SuiteScript connectors are code, and "coming soon" applies only to the Visa-built connector.
- Questions: grouped "Needed to start" and "Needed before go-live" in inventory, report, and plan; the structured `open_question_ids` are the needed-to-start ids and `go_live_question_ids` the rest. Repos with no Authorize.Net code ask nothing; plugin swaps ask no code questions; dynamic amounts, config return/cancel URLs, detected language, environment, and secret store are not asked. Answered currency, country, locale, and sale type are carried into the plan and `get_code_template` placeholders.
- `check_replacement` flags a detected workstream with no replacement, an ARB cancel route without a Subscriptions replacement, and a Silent Post or Authorize.Net webhook handler left in place; it no longer flags answered locale or card-only payment types as samples. `basic_payment` on a hosted or card-on-page source leads with the `uc_session` coding start.
- Wording: existing CIM profiles and ARB subscriptions need the "official PCI-compliant data transfer" (was "manual per-merchant move") in catalogs, flows, checklist, `map_anet_concept`, inventory, and `check_replacement`. The answer key `cim_arb_manual_move_ack` is unchanged.

- Offline end-to-end eval: `python -m tests.eval.run` drives gather, discovery report, plan, propose (dry run), and check over 34 fake merchant cases in `tests/eval/corpus/` (persona fixtures, one case per product and SDK, negatives), scores product, platform, language, companions, workstreams, and open questions against ground truth, and fails CI on rule violations (HTTP Signature offered, echoed canary secrets, invented values, any network attempt) or regressions against `tests/eval/baseline.json`. CI also uploads `eval.json`/`eval.md`, enforces coverage (fail-under 80), and runs a stdio chain test and a stdio eval against the installed wheel.
- Opt-in structured output: with `ANET_VAS_STRUCTURED=1`, gather, inventory, discovery report, and plan replies end with one small fenced `json` block (product, platforms, language, companions, workstreams, open question ids, refused secret paths). Off by default; markdown unchanged.
- Security hardening: tools and prompts mask secrets, keys, and card numbers they would echo back from your input and tell you to rotate a pasted key. Gather refuses more secret files (`.env*`, `secrets.*`, keys, certs, `.npmrc`, `credentials*`), reads `appsettings*.json` with secret values masked, skips links that leave the folder, huge and binary files, and vendored folders, and only fetches https GitHub URLs (no redirects to other hosts).
- `propose_file_writes` refuses git, hook, and CI paths, card numbers, literal keys, and HTTP Signature code; replacing an existing file needs `answers.overwrite=yes` and the dry run shows a diff. Tools carry read-only or destructive hints. Removed the unused HTTP Signature module.

- Inventory no longer treats a test assertion that a field is absent as DPM or AIM evidence. A merchant page that collects a card and a server that posts `x_tran_key` or `createTransactionRequest` classifies as AIM, not DPM. Browser `name=x_card_num` stays DPM. The word invoice, or the product name Invoicing in an expectations file, is not enough to classify Invoicing. Silent Post detection uses `x_silent_post` or `silent_post_url`, not the product name in an expectations file. A JWT form named only in a runbook or notes file is not treated as shown. Present fields ignore that same absence assertion, and stripping removes only the assertion so a real signal on the same line still counts. Green harness is not laptop or human Sandbox proof.
- 0.7.0 packaging: the wheel now bundles the skill (`anet_vas_smb_mcp/bundled_skills/`) next to the catalogs, so `pipx`, `uvx`, and `pip` installs serve the same skill resources without a checkout. A checkout still wins when present. The repo-level `skills/` folder stays the single source; `setup.py` copies it at build time.
- Dropped the unused `requests` dependency. `mcp` minimum is now 1.10 (needed for elicitation). SPDX license metadata and project URLs.
- `docs/install.md`: pipx/uvx installs from GitHub or PyPI, Cursor, Claude Desktop, and Claude Code configs, subagent and skill install, and the release steps.
- CI workflow: tests and smoke on Ubuntu and Windows with Python 3.10 and 3.13, wheel and sdist build, `scripts/check_dist.py`, and a clean install run from outside the repo.
- Release workflow: on a `v*` tag that matches the package version, test, build, check, and publish to PyPI through trusted publishing. Nothing publishes until a maintainer sets up the PyPI trusted publisher and pushes a tag.
- Tests and evidence: cross-tool UC-first contract for DPM, inventory consistency fixtures, and chat-failure negatives for JWT claims, origin, clientVersion exclude, MLE-as-enhancement, and plan/catalog ready on the same answer set. Green harness is not laptop or human Sandbox proof. Packaging stays last.
- Skill gates: conflict-stop shows both tool results and does not ask the user to resolve a lock; catalog, sample, and plan wait until inventory is internally consistent. One current `anet-vas-smb-mcp` before gather. Identity and the skill refuse to start when gather-to-check tools are missing or the auth paragraph is stale. The connected MCP owns destination, claims, MLE, hosts, and open questions. Official pages may be cited. Web search and other-demo HTTP Signature are not fallbacks. Packaging stays last.
- Ask menu: inventory asks only for JWT form when missing, checkout layout, extra payment types, 3-D Secure, saved cards, receipt email, webhook when fulfillment cannot wait, locale, origin, receipt, cancel, secret store when missing, and CIM/ARB acknowledgment. Locked destination, carried amount/currency/country/AVS/CVV, HTTP Signature, skipping MLE, and CIM/ARB export steps are not asked. MLE is not an enhancement. Packaging stays last.
- Ready answers: plan, catalog, templates, and `check_replacement` share one answer set and ready bit. clientVersion defaults to omit; optional pins are MAJOR or MAJOR.MINOR only. Locale stays a tag. Origin is https with a hostname. JWT claim, origin, leftover Authorize.Net path, and MLE-lock disagreements fail the replacement check. Optional MLE stays required ahead of March 1, 2027. Packaging stays last.
- Inventory consistency: question copy matches the detected product; amount, currency, country, AVS/billing, email, CVV, and secret-store names are carried when present; only missing values are asked; AVS and CVV stay on the locked Unified Checkout path. Packaging stays last.
- Destination lock: SIM, DPM, Accept Hosted, and aliases lock to Unified Checkout across skill, map, field map, move catalog, and inventory. Flex only when Unified Checkout cannot do the job shown in the code. Destination is not a merchant ask. If peer surfaces disagree, stop and show both. JWT only. Optional MLE stays required. Packaging stays last.
- Laptop demo × tool-stage ladder runbook for Adam’s Windows session: `docs/laptop-demo-ladder-runbook.md` (fixtures A–E, optional F only when Adam supplies a path, stages 0–6, negatives once, human Sandbox spot-check link). Green harness is not ladder done. Packaging stays last. No MCP-sent payments.
- Skill-first coding gates and official REST Client SDK pointers: router skill owns tool order and required asks (language + JWT form before coding tools). `get_code_template`, `suggest_code_changes`, and related drafts ask or refuse when language or JWT form is unanswered — no silent Python default or sample fills. JWT `rest_sdk` guidance, skill/destination references, plans, templates, and compile-test text name and link official Visa Acceptance / CyberSource REST Client SDK resources (language-aware when answered). No SDK download-on-call, no vendoring, no live version index, placeholders only. Live Pay by Link / Invoicing create stays on `@visaacceptance/mcp`. Packaging stays last.
- Scored ANET demo detection harness: expected-result fixtures under `tests/fixtures/demo_expectations/`, synthetic excerpts under `tests/fixtures/demo_excerpts/`, and `tests/test_demo_detection_harness.py` (miss / false-hit scoring). Covers in-repo SIM and AIM spot-check trees, existing fixtures, CIM/ARB ack, secrets refuse, needs_target, unanswered propose dry-run, HTTP Signature refuse, prompt-injection comments, and lock checks. No payment automation. No assumed `ANET Demos` folder. Human Sandbox spot-check list: `docs/sandbox-payment-spot-check.md`.
- 0.6.0: the move from Authorize.Net to VAS SMB. Router skill renamed to `skills/anet-to-vas-smb-move` (resources `skill://anet-to-vas-smb-move/...`) and worded as a move, not a migration.
- `gather_anet_excerpts` no longer needs `source`. With none, it reads the client's workspace roots, asks the user through MCP elicitation, or returns a `needs_target` question. No scan runs until a target is confirmed. `owner/repo` and `file://` sources are accepted.
- New `write_discovery_report` (five audiences: merchant developer, ISV developer, sales engineer, merchant owner, support) and `suggest_enhancements`.
- New `config/move_catalog.json`: the VAS SMB package confirmed by Adam, platform plugin replacements (Adobe Commerce, OpenCart, PrestaShop, Shopify, WooCommerce, NetSuite; QuickBooks and Sage coming soon), enhancement rules, and audiences.
- Inventory adds Platform plugins, VAS SMB package fit, Move notices (stored-card data transfer, Authorize.Net refunds after cutover), and Enhancement opportunities.
- AIM detection also reads `x_tran_key`, the SOAP endpoint, and Authorize.Net SDK imports. Accept.js wins over DPM when card fields feed `Accept.dispatchData` and no fingerprint shows.
- `check_replacement` accepts an Authorize.Net refund/void-only path when `anet_legacy_refund_path` is answered yes. Any new Authorize.Net charge is still flagged.
- New skill references: `platform-plugins.md`, `enhancements.md`, `cutover.md`. New `.claude/agents/` subagents. New `tests/test_move.py` with fixtures under `tests/fixtures/`.
- Supervised migration surfaces: `gather_anet_excerpts` (local path or public GitHub URL into the excerpt inventory path), `propose_file_writes` (dry-run default; opt-in apply only after required answers and `write_confirm`), CIM/ARB acknowledgment required before `check_replacement` can pass, and `get_compile_test_commands` (commands and expected outcomes only). Secret paths stay refused. No merchant-value invention. No CIM/ARB migration-file invention. No payment send. No full unattended autonomy. Packaging stays last.
- Aligned identity, workflow prompt, skill, and README so `get_catalog_endpoint` sits before `get_api_sample` in the required tool order. Unit and smoke prove that order.
- Ask before requiring partner `solutionId`. Do not add OAuth. Coding starts keep `VAS_SMB_*` placeholders and mirror the secret store the inventory showed, or ask when the excerpts do not show it. Status and error text may stay. Do not log a capture-context JWT, complete-result JWT, PAN, or CVV. Unknown-topic replies keep the prose sentence and also return the unknown name and available names. An unknown catalog path is refused and is not invented.
- Added one loadable router skill at `skills/anet-to-vas-migration/SKILL.md` plus destination references. MCP resources return the same text. Catalog facts stay in the tools. Skill-file packaging waits. The MCP still does not send a payment.
- Added `get_catalog_endpoint` for required and optional properties on catalog paths this MCP already names. Replies include source stamps, the official hubs, and per-endpoint MLE applicability (Optional is required; no crypto samples). Missing merchant values stay questions. Answered PAN, CVV, account, and routing values are marked supplied and are not printed. Boarding stays refused. Unified Checkout session requests keep `allowedPaymentTypes`, `clientVersion`, country, locale, amount, currency, and https origins. eCheck notes do not assume USD or US. The MCP still does not send a payment.
- `check_replacement` scopes Unified Checkout session checks to that destination, keeps HTTP Signature refused, flags a remaining Authorize.Net payment path beside the VAS path, does not flag the words "no dual run", and does not treat a sample value as a merchant answer. Flags name the issue without reprinting a card number. `get_guidance_identity` lists `check_replacement`.
- JWT setup steps cover P12 certificate, shared secret key pair, and REST Client SDK. Unanswered `jwt` asks which form to use. REST Client SDK install and config help is returned only after `rest_sdk` is answered. SMB portals stay `https://cte.acceptance.visa.com/` and `https://acceptance.visa.com/`.
- Inventory detects CIM, ARB, reporting, wallets, PayPal, payer authentication, AVS, and CVV from code signals. A folder name or a client hint is not enough. Companion destination still follows the current integration. Existing CIM profiles and ARB subscriptions keep the manual-move warning. This guide does not invent those steps and does not teach ARB numeric limits. Demo material stays outside the catalog. No folder named ANET Demos is assumed.
- Coding tools no longer default language to Python. An omitted language asks unless inventory excerpts or an answer show one language. Templates and samples keep merchant values as placeholders. The response-code guide keeps decline status `DECLINED` and points at the official response-code page plus Sandbox testing, payments test-data, and Unified Checkout test-card pages. It does not paste a test-card table or fill a test card into a replacement. Packaging stays last. The MCP still does not send a payment.
- Dropped boarding from `list_vas_smb_apis`. `get_guidance_identity` returns the source stamp and the official hubs https://developer.authorize.net, https://docs.visaacceptance.com/vas/experience/, and https://docs.visaacceptance.com/smb/experience/. Tool replies name Sandbox. Locked hosts stay `apitest.visaacceptance.com` and `api.visaacceptance.com`. Follow-on refunds use the confirmed official path `POST /pts/v2/payments/{id}/refunds`.
- Prototype 0.5.0: inventory and migration-plan tools, checkout questions, JWT form kept on the blueprint, Unified Checkout coding start, and replacement checks. Sample placeholders are not merchant answers. HTTP Signature stays refused. Locked destinations stay in force. The MCP still does not send a payment.
- Added `examples/sim-unified-checkout-demo/`, separate sandbox SIM demo material. The MCP may read excerpts a client passes from that folder. The catalog does not absorb the demo. `RUNBOOK.md` now runs the demo locally first, then uses a Cloudflare tunnel or Worker only when Unified Checkout needs an `https` origin. The Worker does not send a payment until sandbox secrets are set.
- Direct eCheck debit uses POST `/pts/v2/payments` on the locked VAS hosts. The path is cited from the Cybersource-path debit page. VAS-branded debit pages supply the fields. Cybersource hosts are not copied.
- Authorize.Net webhook management lists the printed Sandbox URL and the composed Production URL `POST https://api.authorize.net/rest/v1/webhooks`, labeled as the live host plus the printed Sandbox path.
- Authorize.Net `responseCode` 4 stays unpaired as an API crosswalk. Held-for-review labels are described separately: Authorize.Net Held for Review, Payment Center Held for Review, and `AUTHORIZED_PENDING_REVIEW` with `payments.authorization.status.reviewed`.
- Prototype 0.4.0: JWT-only guidance (P12, shared secret key pair, REST Client SDK), MLE shapes without crypto samples, Production/Sandbox host and portal inventory, response-code testing guide, companion product maps, Unified Checkout required fields with https origins, customer-scoped CIM path, official webhook event names, and no dual-run wording.
- Added `get_host_inventory` and `get_response_code_guide`.
- Separated Authorize.Net XML hosts from VAS SMB hosts. ANET production is `https://api.authorize.net/xml/v1/request.api`; ANET sandbox is `https://apitest.authorize.net/xml/v1/request.api`. VAS Sandbox stays `https://apitest.visaacceptance.com`; VAS production stays `https://api.visaacceptance.com`.
- `get_environment_guide` returns both systems. The alias `apitest` is shared, not VAS-only.
- Tests fail if an ANET host is a visaacceptance.com URL or a VAS host is an authorize.net URL.
- Added `docs/run-and-test.md` with Windows steps to install, wire Cursor MCP, smoke tools, run tests, and use the AIM CAS example.
- Linked that guide from README. Packaging and release stay unpublished.

## 0.3.2 — 2026-12-16

- Added a sandbox/CAS-only AIM → custom REST spot-check example under `examples/aim-cas-spot-check/`.
- `scripts/spot_check_aim_cas.py` fails while placeholders remain and does not send a live request.
- Tests keep the example placeholder-only and CAS-only.

## 0.3.1 — 2026-12-16

- Flow steps are parameterized by environment. Production/live bodies use
  `https://api.visaacceptance.com`; sandbox/CAS bodies use `https://apitest.visaacceptance.com`.
- Default hosted `focus=payments` blueprint is SIM/UC (`hosted_sim_dpm_to_uc_flex`), not Relay Response.
- CIM→TMS and ARB→RBS maps, flows, and placeholder samples. Those blueprints hint the companion flows.
- Matching no longer uses notes. `MLE` and bare `API` stay unmapped. `AcceptUI` aliases the SIM/DPM UC or Flex path.
- Node and Python HTTP Signature suggestions use `v-c-date`.
- Tests and smoke cover the five refinements. Locked destinations are unchanged.

## 0.3.0 — 2026-12-16

- Integrator coverage (guidance only): field maps, destination step flows, JWT/HTTP Signature
  implementation notes, placeholder API samples, and troubleshooting.
- New tools: `get_field_map`, `get_integration_flow`, `get_api_sample`, `troubleshoot_integration`.
- Blueprints/checklists distinguish modify-existing vs build-new and sandbox-then-production cutover.
- Skills and MCP prompts require map → field map → flow → blueprint → code changes.
- Pay by Link and Invoicing remain pointers; live execution stays on `@visaacceptance/mcp`.
- Smoke asserts the new tools and fields. Packaging/release work is out of this pass.
- Stdlib `unittest` suite in `tests/test_mcp_guidance.py` (registry, locked mappings, depth,
  field maps, auth, flows, troubleshooting, placeholder-only samples).

## 0.2.2 — 2026-12-16

- Mapping depth: `map_anet_concept` and `get_product_mapping_table` now return pick rules,
  retired ANET pieces, replacements, JWT/HTTP Signature notes, sandbox/CAS vs production,
  hosted vs custom hints, and `@visaacceptance/mcp` non-duplication for each locked path.
- Smoke asserts those sections.

## 0.2.1 — 2026-12-14

- Locked product mappings: SIM/DPM → Unified Checkout or Flex; AIM/ANET API → custom REST;
  Invoicing → Invoicing; Simple Checkout → Pay by Link;
  Relay Response → UC/Flex and/or Webhooks; Silent Post → Webhooks.
- Strengthened naming/notes from `acceptance-journey-compass` (Adam locks win on conflicts).
- Added `get_product_mapping_table`; updated blueprints, catalog (Flex API), and Cursor `.cursor/mcp.json`.
- Smoke script: `scripts/smoke_mcp_tools.py` (12/12 pass); fixed `sim` vs `Simple Checkout` matching.

## 0.2.0 — 2026-12-14

- Locked product scope: guidance/blueprint MCP (not live transaction execution).
- Added blueprint tools: `list_blueprints`, `draft_integration_blueprint`, `suggest_code_changes`,
  `get_environment_guide`, `get_integration_style_guide`.
- Expanded curated catalog: environments (sandbox/CAS + production), hosted vs custom styles,
  blueprints, JWT + HTTP Signature auth details.
- Auth guidance and templates cover both JWT and HTTP Signature; `environment_switch` template added.
- Docs/skills/README updated for Adam's decisions.

## 0.1.0 — 2026-12-14

- Initial scaffold modeled on CyberSource Developer MCP (FastMCP / stdio / pipx-friendly).
- Docs and migration tools for Authorize.Net → Visa Acceptance Solutions SMB.
- Credential env contract placeholders for optional helpers (disabled live execution).
- Agent skills stub for ANET → VAS migration guidance.

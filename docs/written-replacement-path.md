# Written replacement path after answers

Guidance only. This MCP does not write the merchant tree by itself, does not invent merchant values, and does not send a payment. A green unittest, smoke, eval, or sample-demo ladder run is a scorecard. It is not a written replacement and it is not Sandbox proof.

Sample demos live only at https://github.com/adthomps/anet-demo-samples. Those folders are Authorize.Net sources. On `d8fedf364bf28dd293d4af01ea13919ad4aaff8d` no sample folder has a written VAS replacement. Keep those folders as Authorize.Net sources. Write the replacement after the open questions are answered.

Ask and wait. A sample, a usual option, and silence are not answers. Do not fill `jwt_form`, `locale`, `origin`, `checkout_layout`, or any other merchant value from a sample or from this document.

## What stays open until the user answers

Coding start refuses while required start answers stay open. `propose_file_writes` refuses while any required question stays open. `Replacement ready` stays `no` until those answers are present.

| Sample folder | Locked destination | Needed to start |
| --- | --- | --- |
| `sim-sandbox-demo` | Unified Checkout | `jwt_form`, `locale`, `origin`, `checkout_layout` |
| `dpm-sandbox-demo` | Unified Checkout | same four |
| `accept-hosted-sandbox-demo` | Unified Checkout | same four |
| `acceptjs-sandbox-demo` | Unified Checkout | same four |
| `simplecheckout-button-sandbox-demo` | Pay by Link | `jwt_form` |
| `simplecheckout-link-sandbox-demo` | Pay by Link | `jwt_form` |
| `simplecheckout-qrcode-sandbox-demo` | Pay by Link | `jwt_form` |
| `aim-sandbox-demo` | Direct custom API REST | `jwt_form` |
| `anet-api-sandbox-demo` | Direct custom API REST | `jwt_form` |
| `accept-customer-sandbox-demo` | TMS REST manage, no payment action | `jwt_form`, `cim_arb_manual_move_ack` |

Go-live questions stay open until answered. Hosted folders still ask payment types, saved cards, 3-D Secure, and webhook versus wait. Accept Hosted and Accept.js also ask receipt URL, cancel URL, and receipt email when the code does not show them. AIM and ANET API ask `follow_on` when capture, refund, or void are unshown. Simple Checkout asks `amount_mode` before go-live. Every folder asks `partner_integration` when the code does not show a partner. Silence is not a no.

## After answers, stay on the lock

Follow the skill order. Keep the `scan_id`. Call lookup tools the destination needs, then:

1. `get_code_template` for the locked start. Hosted and card-on-page use `uc_session`, then `uc_browser`. AIM and ANET API use the Payments REST start. Accept Customer uses TMS manage and `jwt_auth`. Simple Checkout stays a Pay by Link pointer.
2. `draft_integration_blueprint` and `suggest_code_changes` with the same answers.
3. Write the replacement in the merchant tree, or dry-run `propose_file_writes` and apply only after opt-in.
4. `check_replacement` with the replacement excerpts, the same answers, and `source_files`.
5. `get_compile_test_commands` for host commands only.
6. The developer runs the human Sandbox checklist below. This MCP does not send that payment.

Do not ask the merchant to pick destination. Hosted checkout stays on Unified Checkout. A direct API stays on the matching REST path. Accept Customer stays on TMS REST manage with no payment action. Simple Checkout stays on Pay by Link. Live Pay by Link create stays on `@visaacceptance/mcp`.

## What a written replacement can include without inventing values

Carry what the code already shows. Keep every other merchant value as a placeholder until the user answers.

- Locked destination, official VAS path, and Sandbox host `https://apitest.visaacceptance.com` after the environment is Sandbox.
- Carried facts from the sample code: computed amount, `USD`, `US` where shown, billing or email where shown, `AUTH_CAPTURE` where shown, and the secret store the inventory named.
- JWT only, in the form the user answered: P12 certificate, shared secret key pair, or REST Client SDK. Keep `VAS_SMB_*` names as placeholders in that store.
- Optional request and response MLE shapes `encryptedRequest` and `encryptedResponse`. RSA is RSA-OAEP-256. Do not copy a crypto sample.
- Placeholders for locale, https origin, checkout layout, receipt URL, cancel URL, card data, and any other unanswered field.
- Authorize.Net refund and void only for payments taken before cutover. New payments stay on VAS. There is no dual run.
- CIM and ARB warning and acknowledgment. Do not invent transfer steps.

A written replacement does not include a filled locale, origin, JWT form, layout, test card, demo amount copied as a merchant fact, HTTP Signature, OAuth, or a Sandbox payment sent by this MCP.

## Human Sandbox proof

The developer runs these steps after the replacement is written. This MCP does not run them. Do not mark them done until a developer has run them.

Official pages, without copying card tables into the replacement:

- Response codes: https://developer.visaacceptance.com/api/reference/response-codes.html
- Sandbox testing guide: https://developer.visaacceptance.com/hello-world/testing-guide.html
- Payments Sandbox test data: https://docs.visaacceptance.com/experience/merchant/payments/payments-enterprise/get-started-payments/
- Unified Checkout Sandbox test cards: https://docs.visaacceptance.com/experience/merchant/checkout/unified-checkout/testing/test-cards/test-cards/

Payment decline status is `DECLINED`. Keep session failure, shopper cancel, `INVALID_REQUEST`, and held-for-review labels separate from a decline. Sandbox portal: `https://cte.acceptance.visa.com/`.

### Shared gates

- [ ] Answer `jwt_form`. Create VAS SMB Sandbox REST keys for that form. No Authorize.Net credential carries over.
- [ ] Prove Sandbox JWT with the merchant's own code, the official REST Client SDK, or `scripts/verify_sandbox_credentials.py --confirm yes`. That script is not an MCP tool and does not send a payment.
- [ ] Keep Optional request and response MLE on POST paths.
- [ ] Run the host compile and test commands. This MCP does not run them.
- [ ] Confirm Sandbox results at `https://cte.acceptance.visa.com/`.
- [ ] Store the VAS payment id. An Authorize.Net `transId` is not the VAS follow-on id.

### Hosted and card-on-page: Unified Checkout

Needed before the session can be proven: answered `locale`, exact `https` `origin`, and `checkout_layout`. A local `http://` origin is not enough. Cloudflare is only a testing aid for a public `https` origin.

- [ ] Server creates `POST /uc/v1/sessions` with JWT. Omit `clientVersion` unless a MAJOR or MAJOR.MINOR pin was answered.
- [ ] Browser mounts Unified Checkout from `clientLibrary` and `clientLibraryIntegrity`. The page no longer posts the Authorize.Net form or Accept.js opaque data for a new payment.
- [ ] One Sandbox approval. Server confirms the VAS payment id. A browser return is not that confirmation.
- [ ] One Sandbox decline. Status `DECLINED`. Shopper can retry. A new session is required after expiry.
- [ ] Shopper cancel returns to the merchant cancel route and leaves the order unpaid.
- [ ] Capture, refund, and void against the VAS payment id. Confirm those results in the Sandbox portal.

### Custom API: Payments REST

- [ ] Replacement posts JSON `POST /pts/v2/payments` with JWT. No `merchantAuthentication` block. No `transact.dll` form post for a new payment.
- [ ] `AUTH_CAPTURE` stays a sale: `processingInformation.capture` true. Amounts stay strings.
- [ ] One Sandbox approval and one Sandbox decline. Status `DECLINED`.
- [ ] Capture, refund, and void against the VAS payment id. Confirm those results in the Sandbox portal.
- [ ] Card data stays a placeholder until the developer supplies Sandbox test payment data at run time.

### Accept Customer, Simple Checkout, and Authorize.Net follow-on

- [ ] Accept Customer: TMS REST manage of stored customers and payment instruments. No payment action unless a payment product is also shown.
- [ ] Simple Checkout: Pay by Link pointer only. Live create stays on `@visaacceptance/mcp`.
- [ ] A payment taken on Authorize.Net before cutover is still refunded or voided on Authorize.Net until the refund window closes. Name `refund_window_days` before Production. Do not assume a day count.
- [ ] Existing CIM profiles and ARB subscriptions stay on Authorize.Net until the official PCI-compliant data transfer is done.

This checklist does not send a payment. Sandbox proof for these sample folders is still undone.

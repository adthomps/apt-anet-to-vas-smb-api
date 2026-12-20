# Hosted checkout

Open this reference when inventory names SIM, DPM, Accept Hosted, Accept.js, Accept UI, or the checkout half of Relay Response. Accept Customer is not hosted checkout. Open `references/companions.md` for that form.

The locked destination is Unified Checkout for SIM, DPM, Accept Hosted, Accept.js, Accept UI, and aliases. Flex is the fallback only when Unified Checkout cannot do the job shown in the code. Name that code-backed reason in the tool result. Do not ask the merchant to pick destination. Do not reopen destination fit. If two tools disagree, stop and show both.

## Procedure

1. Call `map_anet_concept`, `get_field_map`, `get_integration_flow` for the Unified Checkout flow, `get_api_sample` for the session sample, and `get_code_template` with `uc_session`.
2. Create the session on the server. Use the session field list the tools return. This guide's Unified Checkout required-field lock wins when an official page omits a required field. Do not copy a minimum example that drops those fields.
3. The browser mounts Unified Checkout from the session result the tools describe.
4. The server confirms payment on the completion path the flow returns.
5. Add receipt and cancel routes from the inventory or the user's answers. Ask when those routes are missing.
6. A decline retry follows `get_response_code_guide`. Payment decline status stays `DECLINED`. The developer runs the Sandbox check. This MCP does not send a payment.
7. Subscribe to webhooks only when fulfillment cannot wait for the shopper. Then open `references/webhooks.md`.
8. The coding start is `uc_session`, not `basic_payment`. A hosted path does not post a card number to the payments endpoint.

## Ask and wait

Ask only for values the inventory did not show. Question copy matches the detected product: a DPM page with card inputs is not a SIM form with no card inputs. Carry amount, currency, country, AVS/billing, email, CVV, and secret-store names when present. Do not re-ask those carried facts or the locked destination. AVS and CVV stay on the Unified Checkout path. Omit `clientVersion` by default. An optional pin is MAJOR or MAJOR.MINOR only. A locale answer must be a tag such as `en_US`. An origin must be https with a hostname, `https://localhost`, or a changing public https origin runtime rule. Language and JWT form must be answered before `get_code_template` or `suggest_code_changes`. A sample, a usual option, and silence are not answers. Do not assume Python or a JWT form.

When JWT form is REST Client SDK, call `get_auth_guidance` with mode=`rest_sdk` for official Visa Acceptance / CyberSource REST Client SDK pointers. Do not download SDKs from this MCP.

## Logging

The developer may keep status and error text. Do not log the capture-context JWT, the complete-result JWT, a PAN, or a CVV.

## Facts that stay in tools

Session fields, the field map, the Unified Checkout flow, samples, and MLE rows stay in the catalog tools. Call those tools. Do not copy their replies into a replacement from memory.

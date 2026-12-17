# ANET → VAS SMB migration skill notes

## Required MCP order

`get_guidance_identity` → `inventory_anet_integration` → `map_anet_concept` → `get_field_map` → `get_integration_flow` → `get_auth_guidance` → `get_host_inventory` → `get_response_code_guide` → `get_api_sample` → ask open questions → `draft_migration_plan` → `get_code_template` → `suggest_code_changes` → `check_replacement`.

## Feature mapping cheat sheet

| Legacy ANET | VAS SMB REST |
|-------------|--------------|
| AIM / createTransaction charge | `POST /pts/v2/payments` |
| Capture / priorAuthCapture | `POST /pts/v2/payments/{id}/captures` |
| Refund / void | `.../refunds`, `.../voids`, `.../reversals` |
| CIM customer profiles | TMS `/tms/v2/customers` and `POST /tms/v2/customers/{customerTokenId}/payment-instruments` |
| ARB | `/rbs/v1/plans`, `/rbs/v1/subscriptions` |
| Accept.js / Accept Hosted | Unified Checkout first |
| Reporting / unsettled | Transaction Search `POST /tss/v2/searches` |
| Direct eCheck debit | `POST /pts/v2/payments` on the locked VAS hosts, `paymentType.name` `check` |
| API Login + Transaction Key | MID + REST Key ID + JWT |

Existing CIM profiles and ARB subscriptions need a manual per-merchant move. Do not invent those steps.

## Auth cutover

1. Create Sandbox JWT keys: P12 certificate, shared secret key pair, or REST Client SDK.
2. Implement JWT signing. HTTP Signature is out of this guide.
3. Move the ANET path to VAS. There is no dual run.
4. Finish the JWT and MLE update by March 2027.

## Partner specifics

- Ask whether this is a partner or technology-partner integration when the code and the answers do not show one.
- Do not add `clientReferenceInformation.partner.solutionId` because a usual partner option exists.
- When a partner integration is shown or answered, keep `VAS_SMB_SOLUTION_ID` as a placeholder. OAuth stays out.
- Merchant claims must identify the **transacting** merchant, not the portfolio org alone.

## Logging

- The developer may keep status and error text.
- Do not log the capture-context JWT, the complete-result JWT, a PAN, or a CVV.

## Secrets

- Keep `VAS_SMB_*` names as placeholders.
- Place them in the secret store the inventory showed.
- If the excerpts do not show the store, ask.
- Do not write a new secret-file layout from demo material.
- Do not copy `.env.example` to `.env` unless that is the store the inventory showed.

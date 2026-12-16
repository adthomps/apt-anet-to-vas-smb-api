# ANET → VAS SMB migration skill notes

## Required MCP order

`map_anet_concept` → `get_field_map` → `get_integration_flow` → `draft_integration_blueprint` → `suggest_code_changes`.

## Feature mapping cheat sheet

| Legacy ANET | VAS SMB REST |
|-------------|--------------|
| AIM / createTransaction charge | `POST /pts/v2/payments` |
| Capture / priorAuthCapture | `POST /pts/v2/payments/{id}/captures` |
| Refund / void | `.../refunds`, `.../voids`, `.../reversals` |
| CIM customer profiles | TMS `/tms/v2/customers`, payment-instruments |
| ARB | `/rbs/v1/plans`, `/rbs/v1/subscriptions` |
| Accept.js | Microform / Unified Checkout |
| Unsettled / reporting | TSS `/tss/v2/searches` |
| API Login + Transaction Key | MID + REST Key ID + Shared Secret or P12 |

## Auth cutover

1. Create sandbox REST keys (Shared Secret or Certificate).
2. Implement HTTP Signature **or** JWT signing (JWT preferred).
3. Dual-run critical payment paths.
4. Schedule JWT + MLE before platform deadlines.

## Partner specifics

- Set `clientReferenceInformation.partner.solutionId`.
- Merchant claims must identify the **transacting** merchant, not the portfolio org alone.

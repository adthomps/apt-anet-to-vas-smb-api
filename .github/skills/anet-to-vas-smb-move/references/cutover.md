# Cutover notices

Open this reference before `draft_migration_plan` and again before `get_migration_checklist`. These notices go into every plan, flow, and discovery report the user receives.

## Stored card data (CIM and ARB)

1. The move covers the code and system changes for TMS and Subscriptions: new customer and payment-instrument calls, new subscription setup, and token storage in the merchant's own records.
2. Existing CIM profiles and ARB subscriptions hold card data that code cannot move. They need the official PCI-compliant data transfer, which the merchant requests separately.
3. Keep existing customers and subscribers on Authorize.Net until that transfer is done. Say so in the plan.
4. Do not invent transfer steps, export scripts, or bulk-import files. The user must acknowledge the transfer (`cim_arb_manual_move_ack`) before `check_replacement` can pass.

## Payments taken on Authorize.Net

1. New payments never go to Authorize.Net after cutover. There is no dual run.
2. Payments taken on Authorize.Net before cutover are still refunded, voided, or captured on Authorize.Net.
3. Keep a narrow Authorize.Net follow-on path, refund and void only, until the refund window for the last Authorize.Net payment closes. Then retire it in a later change.
4. When the replacement keeps that path, answer `anet_legacy_refund_path` yes. `check_replacement` then accepts a refund/void-only Authorize.Net path and still flags any new Authorize.Net charge.

## Retiring Authorize.Net code

Retire the remaining Authorize.Net code in a separate change after the VAS SMB path is confirmed in Production and the refund window has closed. Git history is the rollback.

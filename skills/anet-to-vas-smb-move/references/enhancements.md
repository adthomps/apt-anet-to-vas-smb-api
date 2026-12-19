# Enhancement opportunities

Open this reference after the core move is mapped, before `draft_migration_plan`.

A move from Authorize.Net to VAS SMB is a chance to use VAS SMB features the merchant does not use today. Enhancements are optional and stay separate from the core move. Optional MLE is required ahead of March 1, 2027 and is not an enhancement. Keep layout as a required core ask, not an enhancement. Payment types beyond the current page, 3-D Secure, saved cards, receipt email, and a webhook only when fulfillment cannot wait stay optional extras after the core move.

## Procedure

1. After the core move is mapped, call `suggest_enhancements` with the same excerpts. Inventory and discovery wait and do not list extras at the first scan.
2. Present each item with what it improves and its rough effort (none, config, or code).
3. Ask the merchant which ones they want now, later, or not at all. Wait for the answer. Silence is not a yes.
4. Add only the opted-in items to the plan, as separate steps after the core move. The core move stays small and testable on its own.
5. Use only capabilities in the VAS SMB package. A need outside it is marked confirm entitlement.

## Facts that stay in tools

The enhancement list, its conditions, and the VAS SMB package live in the MCP catalog. Do not copy them into this reference.

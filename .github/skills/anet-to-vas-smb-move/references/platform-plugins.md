# Platform plugins

Open this reference when inventory lists a platform under "Platform plugins".

Many SMB merchants take payments through an e-commerce or accounting platform plugin, not custom code. For them the move is a plugin swap.

## Procedure

1. Read the "Platform plugins" section of the inventory. It names the platform, the signals it matched, and whether the Authorize.Net module itself showed.
2. When the Authorize.Net module showed, the move is a plugin swap. Point the merchant to the VAS SMB replacement the inventory names, with its link. Do not propose code changes inside the platform plugin.
3. When only the platform showed, ask whether payments run through the platform's Authorize.Net plugin or through custom code. Wait for the answer.
4. When the replacement is marked coming soon, tell the merchant it is not available yet. Do not suggest a substitute the catalog does not name.
5. Custom code around the plugin (order hooks, reporting jobs, refunds called from back-office scripts) still follows the other references.
6. The stored-card and refund notices in `references/cutover.md` still apply to a plugin swap.

## Facts that stay in tools

The platform list, its signals, and the replacement links live in the MCP catalog. Call `inventory_anet_integration` or `write_discovery_report`. Do not copy the list into this reference.

# Pointer products

Open this reference when inventory names Simple Checkout or Invoicing.

Simple Checkout moves to Pay by Link. Invoicing moves to Invoicing. Those destinations are locked. Do not ask the merchant to confirm the locked fit or to pick a destination.

## Procedure

1. Call `map_anet_concept`, `get_field_map`, `get_integration_flow`, and `get_api_sample` for the pointer path.
2. Draft the move. Describe the draft fields the tools return.
3. Live create stays on `@visaacceptance/mcp`. This MCP does not create a live link or invoice.
4. Ask the open questions the inventory returned. A sample, a usual option, and silence are not answers.
5. Do not treat a pointer sample as a merchant fact.

## Facts that stay in tools

Pointer flows and samples stay in the catalog. Call those tools. Do not add a live Pay by Link or Invoicing tool to this MCP.

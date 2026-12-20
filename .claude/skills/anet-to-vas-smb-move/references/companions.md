# Companions

Open this reference when inventory names CIM, ARB, reporting, wallets, PayPal, payer authentication, AVS, or CVV. CIM and ARB may arrive as XML, JSON, or SOAP. SOAP is not the Payment API.

Inventory decides the companion from code signals. A folder name or a client hint is not enough. Companion detection does not invent a destination.

## Procedure

1. The companion follows the current integration. Hosted checkout still goes to Unified Checkout. A direct API stays on the matching REST path. AVS and CVV stay on that card-payment path.
2. Call `map_anet_concept` and `get_field_map` for the named companion. Call the companion flow the tools list.
3. Existing CIM profiles and ARB subscriptions need the official PCI-compliant data transfer. Warn that this move is required to continue existing profiles and subscriptions. The user must acknowledge that requirement before `check_replacement` can pass. Do not invent the transfer steps.
4. For ARB, cover schedule, statuses, interval lock, and same-day first-charge wording from the tools. Do not teach ARB numeric limits.
5. New CIM work uses the customer-scoped payment-instrument path the tools name.
6. Reporting uses Transaction Search as the tools describe it. Do not invent a reporting endpoint.

## Ask and wait

Ask when the inventory names a companion but does not show a value VAS needs. A usual wallet, a usual payer-auth option, or silence is not an answer.

## Facts that stay in tools

Field maps and companion flows stay in the catalog. Call those tools. Do not copy a companion field list into this reference.

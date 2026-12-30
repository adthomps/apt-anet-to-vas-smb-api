# Companions

Open this reference when inventory names Accept Customer, CIM, ARB, reporting, wallets, PayPal, payer authentication, AVS, or CVV. CIM, ARB, and reporting may arrive as XML, JSON, or SOAP. SOAP is not the Payment API. SOAP CIM maps to TMS REST. SOAP ARB maps to Subscriptions REST. ARB-only code locks to Subscriptions REST after the PCI acknowledgment. SOAP reporting follows the reporting REST map. If excerpts show SOAP used as a charge API, ask.

Inventory decides the companion from code signals. A folder name or a client hint is not enough. Companion detection does not invent a destination.

## Procedure

1. The companion follows the current integration. Hosted checkout still goes to Unified Checkout. A direct API stays on the matching REST path. AVS and CVV stay on that card-payment path.
2. Call `map_anet_concept` and `get_field_map` for the named companion. Call the companion flow the tools list.
3. Existing CIM profiles and ARB subscriptions need the official PCI-compliant data transfer. Warn that this move is required to continue existing profiles and subscriptions. The user must acknowledge that requirement before `check_replacement` can pass. Do not invent the transfer steps.
4. For ARB, cover schedule, statuses, interval lock, and same-day first-charge wording from the tools. Do not teach ARB numeric limits. When ARB is the only shown product, lock Subscriptions REST after the PCI acknowledgment. Do not invent a charge product.
5. New CIM work uses the customer-scoped payment-instrument path the tools name.
6. Accept Customer has no direct payment action. The replacement is TMS REST manage: customer and customer-scoped payment-instrument add, edit, change, and delete. Use customer shipping on that same customer path when the current form manages shipping. Do not lock Unified Checkout. Do not run Unified Checkout session checks. Do not add `POST /pts/v2/payments` unless a payment product is also shown or claimed. Do not invent a VAS hosted Accept Customer page.
7. Reporting maps each shown Authorize.Net method to the related VAS reporting REST call the tools name. getTransactionDetails uses GET /tss/v2/transactions/{id}. getTransactionList, getUnsettledTransactionList, and getTransactionListForCustomer use POST /tss/v2/searches. getSettledBatchList and getBatchStatistics use GET /reporting/v3/payment-batch-summaries. Do not collapse every reporting call onto Transaction Search. Do not invent a reporting endpoint. Reporting-only code locks to reporting REST. Payments REST is not the destination.

## Ask and wait

Ask when the inventory names a companion but does not show a value VAS needs. A usual wallet, a usual payer-auth option, or silence is not an answer.

## Facts that stay in tools

Field maps and companion flows stay in the catalog. Call those tools. Do not copy a companion field list into this reference.

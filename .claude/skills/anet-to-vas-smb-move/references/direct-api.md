# Direct API

Open this reference when inventory names AIM or ANET API XML or JSON, reporting on that custom API, SOAP CIM, SOAP ARB, ARB-only JSON or XML, SOAP reporting, or a direct eCheck debit. SOAP is not the Payment API.

The locked destination is the matching REST path for that current integration. AIM and ANET API payments stay on Payments REST. Each shown reporting method maps to the related VAS reporting REST call. Reporting-only code locks to reporting REST. SOAP CIM maps to TMS REST. SOAP ARB maps to Subscriptions REST. ARB-only code locks to Subscriptions REST after the PCI acknowledgment. SOAP reporting follows the reporting REST map. If excerpts show SOAP used as a charge API, ask. Call `map_anet_concept` for the path. Do not move a direct API onto Unified Checkout unless the current integration is hosted checkout. Credentials move to JWT.

## Procedure

1. Call `map_anet_concept`, `get_field_map`, `get_integration_flow` for the direct REST flow, and `get_api_sample` for the matching sample.
2. Use the REST path the tools return. A card sale and a direct eCheck debit stay on the payments path the tools name. Do not copy hosts from a page that is not this guide's locked VAS host inventory.
3. Follow-on ids come from the VAS response. Do not treat an Authorize.Net transaction id as the VAS follow-on id.
4. Carry the sale type from the inventory. `AUTH_CAPTURE` stays a sale when that is what the code showed.
5. A card number stays a placeholder until the code or the user supplied one. Do not fill a test card into the replacement.
6. Direct eCheck fields stay the VAS-branded debit fields the field map returns.
7. The coding start follows the direct REST template the tools return. Do not start an AIM replacement from `uc_session`.
8. When JWT form is REST Client SDK, call `get_auth_guidance` with mode=`rest_sdk` and point the merchant tree at the official Visa Acceptance / CyberSource REST Client SDK for that language. Do not download the SDK from this MCP.

## Ask and wait

Ask for amount, currency, sale type, language, JWT form, and any required payment field the inventory did not show. Language and JWT form must be answered before `get_code_template` or `suggest_code_changes`. A sample, a usual option, and silence are not answers. Do not assume Python or a JWT form.

## Official REST Client SDK

- Index: https://developer.visaacceptance.com/resources/rest-api-sdks.html
- Install intro: https://developer.visaacceptance.com/docs/vas/en-us/platform/developer/all/rest/rest-getting-started/restgs-sdk-intro/restgs-sdk-install-intro.html
- Setup tutorial: https://docs.visaacceptance.com/experience/merchant/get-started/rest-sdk/sdk-integration/

## Facts that stay in tools

Payments field detail, sale and follow-on samples, and capture, refund, and void paths stay in the catalog tools. Call those tools before the coding start.

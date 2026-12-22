"""Placeholder templates for refund-window, TMS, subscriptions, webhooks, MLE, and IDs.

Skeletons only. No secrets, no live hosts filled in, no payment send.
"""

from __future__ import annotations


def webhook_verifier_template(language: str) -> str:
    return (
        "# Template: webhook_verifier\n\n"
        "Replace Silent Post and Relay Response with a VAS webhook handler. "
        "Verify `v-c-signature` with HMAC, rotate keys without dropping the previous key "
        "until the new key is confirmed, and reject events outside the replay window. "
        "Placeholders only.\n\n"
        f"- Language: `{language or 'unanswered'}`\n"
        "- Secret: `VAS_SMB_WEBHOOK_SECRET` in the store the inventory showed.\n"
        "- Check the signature header before parsing the body as a payment event.\n"
        "- Keep the previous webhook key until rotation is confirmed.\n"
        "- Reject a timestamp outside the replay window.\n"
        "- Payment and Unified Checkout webhook MLE uses a separate subscription certificate.\n"
        "- Do not log the raw body when it can contain a PAN.\n"
        "- This template does not send a payment.\n"
    )


def anet_refund_only_guard_template(language: str) -> str:
    return (
        "# Template: anet_refund_only_guard\n\n"
        "Keep a narrow Authorize.Net wrapper for pre-cutover orders only. "
        "Allow `refundTransaction` and `voidTransaction`. Reject new charges, "
        "auth-capture, and profile charges. There is no dual run for new payments.\n\n"
        f"- Language: `{language or 'unanswered'}`\n"
        "- Permit refund and void for a stored Authorize.Net `transId`.\n"
        "- Refuse `authCaptureTransaction`, `authOnlyTransaction`, and any new sale.\n"
        "- After the refund window closes, remove this wrapper.\n"
        "- This template does not send a payment.\n"
    )


def cim_to_tms_template(language: str) -> str:
    return (
        "# Template: cim_to_tms\n\n"
        "Adapter skeleton from SOAP CIM / customer profiles to TMS REST. "
        "Existing profiles move only through the official PCI-compliant data transfer. "
        "This template does not invent transfer steps.\n\n"
        f"- Language: `{language or 'unanswered'}`\n"
        "- Store Authorize.Net `customerProfileId` and `customerPaymentProfileId` beside "
        "VAS TMS `customerId` and `paymentInstrumentId`.\n"
        "- New stored cards use TMS REST manage. Do not create CIM profiles after cutover.\n"
        "- JWT only. Ask which form to use.\n"
        "- This template does not send a payment.\n"
    )


def arb_to_subscriptions_template(language: str) -> str:
    return (
        "# Template: arb_to_subscriptions\n\n"
        "Adapter skeleton from SOAP ARB to Subscriptions REST. "
        "Keep ARB running until the official PCI-compliant data transfer finishes and "
        "the VAS subscription schedule is live. This template does not invent transfer steps.\n\n"
        f"- Language: `{language or 'unanswered'}`\n"
        "- Create a plan, then a subscription. Store Authorize.Net `subscriptionId` beside "
        "VAS RBS `subscriptionId`.\n"
        "- Do not cancel ARB before the Subscriptions schedule is live.\n"
        "- JWT only.\n"
        "- This template does not send a payment.\n"
    )


def mle_middleware_template(language: str) -> str:
    return (
        "# Template: mle_middleware\n\n"
        "Structural `encryptedRequest` / `encryptedResponse` middleware. "
        "Optional request and response MLE is required. GET and DELETE request MLE stays N/A. "
        "Not Enabled stays Not Enabled. RSA is RSA-OAEP-256 only. "
        "Required ahead of March 1, 2027.\n\n"
        f"- Language: `{language or 'unanswered'}`\n"
        "- Look up the endpoint with `get_catalog_endpoint` before wrapping a body.\n"
        "- Mandatory or Optional-required: encrypt the request as `encryptedRequest` and "
        "decrypt `encryptedResponse`.\n"
        "- N/A: send the plaintext JSON the catalog shows.\n"
        "- Not Enabled: do not add MLE.\n"
        "- Payment and Unified Checkout webhook MLE uses a separate subscription certificate.\n"
        "- Do not paste a crypto recipe. REST Client SDK can construct MLE when that form was answered.\n"
        "- This template does not send a payment.\n"
    )


def db_id_migration_template() -> str:
    return (
        "# Template: db_id_migration\n\n"
        "Schema and dual-lookup guide. Keep Authorize.Net ids beside VAS ids so "
        "pre-cutover orders refund on Authorize.Net and post-cutover orders refund on VAS.\n\n"
        "| Authorize.Net | VAS SMB |\n"
        "| --- | --- |\n"
        "| `transId` | Payments `id` |\n"
        "| `customerProfileId` | TMS `customerId` |\n"
        "| `customerPaymentProfileId` | TMS `paymentInstrumentId` |\n"
        "| `subscriptionId` | RBS `subscriptionId` |\n\n"
        "- Add nullable VAS columns. Do not overwrite the Authorize.Net id.\n"
        "- Lookup: if the VAS id is present, use VAS. If only the Authorize.Net id is present "
        "and the order is pre-cutover, refund or void on Authorize.Net.\n"
        "- Returned TMS and RBS ids from the official PCI-compliant data transfer fill the VAS columns. "
        "Do not invent those ids.\n"
        "- This template does not send a payment.\n"
    )


def sandbox_smoke_script_template(language: str, jwt_form: str) -> str:
    return (
        "# Template: sandbox_smoke_script\n\n"
        "Read-only Sandbox check the developer runs locally. "
        "`GET /reporting/v3/report-definitions` on `https://apitest.visaacceptance.com`. "
        "This MCP does not run the call, does not read a P12 file, and does not send a payment.\n\n"
        f"- Language: `{language or 'unanswered'}`\n"
        f"- JWT form: `{jwt_form or 'unanswered'}`\n"
        "- Load `VAS_SMB_MERCHANT_ID` and the form's key material from the environment. "
        "Do not hard-code secrets.\n"
        "- Sign one JWT. `request-method` is `get`. No `digest` on this empty GET.\n"
        "- Call only the Sandbox host. Refuse Production.\n"
        "- Print pass or fail. Do not print the secret, the P12 password, or the JWT.\n"
        "- P12: the local script may open the P12 path from the environment. This MCP never reads that file.\n"
        "- REST Client SDK: use the official SDK client for the same read-only GET.\n"
        "- Shared secret: HS256 JWT with the shared secret key pair.\n"
    )


NEW_TEMPLATES = {
    "webhook_verifier": webhook_verifier_template,
    "anet_refund_only_guard": anet_refund_only_guard_template,
    "cim_to_tms": cim_to_tms_template,
    "arb_to_subscriptions": arb_to_subscriptions_template,
    "mle_middleware": mle_middleware_template,
}

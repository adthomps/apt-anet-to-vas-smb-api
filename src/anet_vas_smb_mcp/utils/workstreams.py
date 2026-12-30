"""Workstreams of a full Authorize.Net -> VAS SMB move, derived from the scanned code.

A merchant app is rarely one product. A typical shop has a checkout page, a server
charge route, saved cards (CIM), subscriptions (ARB), a Silent Post or webhook
receiver, a reporting job, and refunds of payments already taken on Authorize.Net.
Each of those is a workstream with its own changes, files, VAS endpoints, open
questions, and Sandbox checks. ``detect_workstreams`` finds them from excerpts;
``workstream_sections`` renders them for ``draft_move_plan``.

Endpoints come from ``catalog_endpoints.json`` and flows from
``guidance_catalog.json``; nothing here invents a path. No network, no payment.
"""

from __future__ import annotations

import re
from typing import Any

from anet_vas_smb_mcp.domain.destination import HOSTED_UC_PRODUCTS
from anet_vas_smb_mcp.domain.facts import echeck_shown
from anet_vas_smb_mcp.domain.platforms import detect_platforms
from anet_vas_smb_mcp.utils.catalog import load_catalog_endpoints, load_guidance_catalog
from anet_vas_smb_mcp.utils.constants import DATA_TRANSFER
from anet_vas_smb_mcp.utils.scan import format_locations, locate

HOSTED_PRODUCTS = set(HOSTED_UC_PRODUCTS) | {"Relay Response"}
PAYMENT_PRODUCTS = HOSTED_PRODUCTS | {"AIM", "ANET API", "Simple Checkout", "Silent Post"}

GATEWAY_NAME_NOTE = (
    "App code reads the Authorize.Net gateway name. That part is code: update it to recognise the replacement "
    "gateway's name as well (read the name from a Sandbox order placed through the replacement; do not guess it), "
    "and keep recognising the old name for orders taken before cutover."
)
SHOPIFY_ADMIN_NOTE = "The merchant switches the payment gateway in Shopify admin (Settings > Payments); no app code does that."

# Display order in the plan.
ORDER = (
    "plugin_swap",
    "checkout",
    "server_charge",
    "cim_to_tms",
    "arb_to_subscriptions",
    "webhooks",
    "reporting",
    "pay_by_link",
    "wallets",
    "payer_auth",
    "virtual_terminal",
    "partner_onboarding",
    "anet_refund_only",
)

TITLES = {
    "plugin_swap": "Platform plugin swap",
    "checkout": "Checkout to Unified Checkout",
    "server_charge": "Server charge to the REST Payments API",
    "cim_to_tms": "CIM saved cards to TMS",
    "arb_to_subscriptions": "ARB subscriptions to Subscriptions (Recurring Billing)",
    "webhooks": "Silent Post / Authorize.Net webhooks / relay handler to VAS Webhooks",
    "reporting": "Reporting to related VAS reporting REST",
    "pay_by_link": "Simple Checkout to Pay by Link",
    "wallets": "Wallets (Apple Pay, Google Pay) in the replacement checkout",
    "payer_auth": "3-D Secure / Payer Authentication",
    "virtual_terminal": "Virtual Terminal (no code)",
    "partner_onboarding": "Partner and multi-merchant onboarding",
    "anet_refund_only": "Authorize.Net refund-only path for payments taken before cutover",
}

SIGNALS: dict[str, str] = {
    "checkout": (
        r"Accept\.js|AcceptUI|Accept\.dispatchData|opaqueData|transact\.dll|\bx_fp_hash\b|accept\.authorize\.net/payment"
        r"|test\.authorize\.net/payment|get_?hosted_?payment_?page|\bx_card_num\b|\bx_relay_url\b"
        r"|id=[\"'](?:cardNumber|cardCode)[\"']|\bcardData\b"
    ),
    "raw_card": (
        r"setCardNumber\(|CreditCardType\.new\(|creditCard\s*=|\"cardNumber\"\s*:|req\.body\.cardNumber"
    ),
    "server_charge": (
        r"(?<![A-Za-z])(?:auth_?capture|auth_?only|capture_?only|prior_?auth_?capture)_?transaction"
        r"|create_?transaction_?(?:request|controller)|\bcreate_transaction\b|\bx_tran_key\b|authorize\.net/soap"
    ),
    "cim_to_tms": (
        r"customer_?(?:payment_?)?profile|CreateCustomerProfile|getHostedProfilePage|Customer Information Manager"
    ),
    "arb_to_subscriptions": r"ARB[A-Za-z]*Subscription|\bx_subscription_id\b|Automated? Recurring Billing",
    "webhooks": (
        r"X[-_]ANET[-_]SIGNATURE|net\.authorize\.(?:payment|customer|fraud)\.[a-z.]+|\bx_SHA2_Hash\b|\bx_MD5_Hash\b|silent[-_ ]?post"
        r"|(?:\$_POST|\$_REQUEST|request\.(?:form|POST|body|params|values))\s*(?:\[|\.get\(|\()\s*['\"]x_response_code"
    ),
    "reporting": (
        r"get_?settled_?batch_?list|get_?transaction_?list(?:_?for_?customer)?"
        r"|get_?unsettled_?transaction_?list|get_?transaction_?details|get_?batch_?statistics"
    ),
    "relay": r"\bx_relay_url\b",
    "pay_by_link": r"buy now|simple checkout|payment button",
    "wallets": r"APPLE\.INAPP|GOOGLE\.INAPP|Apple Pay|Google Pay",
    "payer_auth": r"cardholderAuthentication|payerAuthentication|3-D Secure|AuthorizenetCardinal",
    "virtual_terminal": r"Virtual Terminal",
    "partner_onboarding": (
        r"solution_?id|solutionId|solution\.id|tenant[\w.]*(?:api_)?login_id|tenant[\w.]*transaction_key"
        r"|TenantGatewayCredentials|technology partner"
    ),
    "anet_refund_only": (
        r"refund_?transaction|void_?transaction|prior_?auth_?capture_?transaction|REFUNDTRANSACTION|VOIDTRANSACTION"
    ),
    # App code that branches on the Authorize.Net gateway name (Shopify `gateway === "authorize_net"`).
    "gateway_name_code": (
        r"(?:gateway|payment_?method|payment_?gateway)\w*[\"'\]]*\s*(?:===?|!==?)\s*[\"']authorize[_-]?net\w*[\"']"
        r"|[\"']authorize[_-]?net\w*[\"']\s*(?:===?|!==?)\s*[\w.]*(?:gateway|payment_?method)"
    ),
    "plugin_swap": r"WC_Gateway_Authorize_Net\w*|authorize_net_\w+|Magento_Authorizenet\w*|authorizenet_\w+|authorizeaim|module-authorizenet\S*",
}

ENDPOINT_IDS = {
    "checkout": ("uc_session", "payment_token"),
    "server_charge": ("payment_sale", "payment_capture", "payment_refund", "payment_void", "payment_reversal"),
    "cim_to_tms": (
        "tms_customer",
        "tms_customer_get",
        "tms_customer_update",
        "tms_customer_delete",
        "tms_payment_instrument",
        "tms_payment_instruments_list",
        "tms_payment_instrument_get",
        "tms_payment_instrument_update",
        "tms_payment_instrument_delete",
    ),
    "arb_to_subscriptions": ("rbs_plan", "rbs_subscription"),
    "webhooks": ("webhook_subscribe",),
    "reporting": (
        "tss_search",
        "tss_transaction_get",
        "reporting_payment_batch_summaries",
        "reporting_reports",
        "reporting_report_downloads",
        "reporting_report_definitions",
    ),
    "pay_by_link": ("pay_by_link_pointer",),
    "wallets": ("uc_session",),
    "payer_auth": ("uc_session",),
    "partner_onboarding": (),
    "virtual_terminal": (),
    "plugin_swap": (),
    "anet_refund_only": (),
}

FLOWS = {
    "checkout": "uc_capture_complete",
    "server_charge": "custom_rest_payment_refund_void",
    "cim_to_tms": "cim_to_tms",
    "arb_to_subscriptions": "arb_to_rbs",
    "webhooks": "webhook_subscribe_verify",
    "reporting": "reporting_transaction_search",
    "pay_by_link": "pay_by_link_pointer",
}

# Which open questions belong to which workstream. Others are shared.
QUESTION_WORKSTREAM = {
    "country": "checkout",
    "locale": "checkout",
    "origin": "checkout",
    "receipt_url": "checkout",
    "cancel_url": "checkout",
    "checkout_layout": "checkout",
    "add_payment_types": "checkout",
    "save_credentials": "checkout",
    "payer_auth": "checkout",
    "fulfillment_needs_webhook": "checkout",
    "send_receipt_email": "checkout",
    "currency": "checkout",
    "amount": "checkout",
    "capture": "server_charge",
    "bill_to": "server_charge",
    "follow_on": "server_charge",
    "cim_arb_manual_move_ack": "cim_to_tms",
    "webhook_url": "webhooks",
    "webhook_events": "webhooks",
    "health_check_url": "webhooks",
    "link_shape": "pay_by_link",
    "amount_mode": "pay_by_link",
    "anet_legacy_refund_path": "anet_refund_only",
    "vas_boarding_scope": "partner_onboarding",
    "vas_solution_id": "partner_onboarding",
    "partner_integration": "partner_onboarding",
}

# Questions needed to start building (Sandbox). Everything else is needed before go-live.
START_QUESTIONS = {
    "environment",
    "language",
    "jwt_form",
    "sdk_signing_key",
    "sdk_new_package",
    "sdk_tls_proxy",
    "product",
    "country",
    "locale",
    "origin",
    "currency",
    "amount",
    "checkout_layout",
    "secret_store",
    "capture",
    "cim_arb_manual_move_ack",
    "link_shape",
    "client_version",
    "vas_solution_id",
    "q_intent",
    "q_card_entry",
    "q_product_names",
    "q_plugin_or_custom",
    "q_platform",
    "q_saved_cards",
}


def question_stage(qid: str) -> str:
    return "start" if qid in START_QUESTIONS else "go_live"


def _active_platforms(facts: dict[str, Any], code: str) -> list[dict[str, Any]]:
    return [p for p in detect_platforms(code, list(facts.get("paths") or [])) if p.get("anet_module_shown")]


def _items(facts: dict[str, Any]) -> list[dict[str, Any]]:
    items = facts.get("items")
    if items:
        return list(items)
    return [{"path": path, "excerpt": ""} for path in facts.get("paths") or []]


def detect_workstreams(
    product: str,
    facts: dict[str, Any] | None,
    companions: list[dict[str, Any]] | None = None,
    answers: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Return ordered workstreams ``[{id, title, locations, notes}]`` found in the excerpts."""
    facts = facts or {}
    answers = answers or {}
    companions = companions if companions is not None else list(facts.get("companions") or [])
    companion_ids = {str(item.get("id") or "") for item in companions}
    items = _items(facts)
    code = str(facts.get("code_blob") if "code_blob" in facts else facts.get("blob") or "")
    found: dict[str, dict[str, Any]] = {}

    def add(ws_id: str, locations: list[dict[str, Any]] | None = None, note: str = "") -> None:
        row = found.setdefault(ws_id, {"id": ws_id, "title": TITLES.get(ws_id, ws_id), "locations": [], "notes": []})
        for loc in locations or []:
            if loc not in row["locations"]:
                row["locations"].append(loc)
        if note and note not in row["notes"]:
            row["notes"].append(note)

    def where(ws_id: str, limit: int = 6, include_docs: bool = False) -> list[dict[str, Any]]:
        return locate(items, SIGNALS[ws_id], limit=limit, include_docs=include_docs)

    platforms = _active_platforms(facts, code)
    plugin = bool(platforms)
    plugin_paths = {str(loc.get("path") or "") for loc in where("plugin_swap")} if plugin else set()

    def beside_plugin(locations: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not plugin:
            return locations
        return [loc for loc in locations if str(loc.get("path") or "") not in plugin_paths]

    custom_checkout = bool(beside_plugin(where("checkout")))
    custom_charge = bool(beside_plugin(where("server_charge")))
    if plugin:
        names = ", ".join(str(p.get("name")) for p in platforms)
        add("plugin_swap", where("plugin_swap"), f"Platform with its Authorize.Net module: {names}.")
        gateway_code = where("gateway_name_code")
        if gateway_code:
            add(
                "plugin_swap",
                gateway_code,
                GATEWAY_NAME_NOTE + (" " + SHOPIFY_ADMIN_NOTE if any(p.get("id") == "shopify" for p in platforms) else ""),
            )

    if (not plugin) or custom_checkout or custom_charge:
        if product in HOSTED_PRODUCTS or (
            custom_checkout and product not in {"AIM", "ANET API", "Simple Checkout", "Reporting"}
        ):
            add("checkout", beside_plugin(where("checkout")))
        elif product in {"Simple Checkout"} and not plugin:
            add("pay_by_link", where("pay_by_link"))
        raw = where("raw_card")
        if facts.get("raw_card_on_server") and raw:
            add(
                "checkout",
                raw,
                "Raw card data reaches the server today. The move adds a Unified Checkout capture step "
                "(Flex only when Unified Checkout cannot) so card data stops reaching your server.",
            )
        charge = beside_plugin(where("server_charge"))
        if product == "Accept Hosted":
            # The hosted token request names a transactionType but is not a server charge.
            charge = beside_plugin(
                locate(items, r"create_?transaction_?(?:request|controller)|\bcreate_transaction\b", limit=6)
            )
        if charge and product not in {"Reporting"}:
            add("server_charge", charge)
        elif product in {"AIM", "ANET API"} and not plugin:
            add("server_charge", [])

    if "CIM" in companion_ids or product == "Accept Customer":
        add("cim_to_tms", where("cim_to_tms"))
    if "ARB" in companion_ids:
        add("arb_to_subscriptions", where("arb_to_subscriptions"))
    hooks = where("webhooks")
    if str(facts.get("relay") or "") in {"on", "url present"}:
        hooks = hooks + where("relay")
    if product in {"Silent Post", "Relay Response"} or (hooks and not plugin):
        add("webhooks", hooks)
    if str(answers.get("fulfillment_needs_webhook") or "").strip().lower() in {"webhook", "yes"}:
        add("webhooks", [], "Fulfillment waits for the webhook uc.orders.transactionresults (answered).")
    if "reporting" in companion_ids or product == "Reporting":
        add("reporting", where("reporting"))
    if "wallets" in companion_ids:
        add("wallets", where("wallets"))
    if "payer_authentication" in companion_ids:
        add("payer_auth", where("payer_auth"))
    vt = where("virtual_terminal", include_docs=True)
    if vt:
        docs_only = all(
            str(loc["path"]).lower().endswith((".md", ".txt", ".rst", ".markdown")) for loc in vt
        )
        add(
            "virtual_terminal",
            vt,
            "Mentioned in docs; no code to change." if docs_only else "No code to change.",
        )
    partner_yes = str(answers.get("partner_integration") or answers.get("partner") or "").strip().lower() in {
        "yes",
        "y",
        "true",
        "partner",
        "isv",
        "technology partner",
        "tech partner",
    }
    if facts.get("partner_shown") or partner_yes:
        add("partner_onboarding", where("partner_onboarding") if facts.get("partner_shown") else [])
    if facts.get("multi_tenant"):
        add(
            "partner_onboarding",
            list(facts.get("multi_tenant_locations") or []),
            "Multi-tenant: Authorize.Net credentials are held per tenant. Each tenant moves on its own, "
            "pilot tenant first; see the Multi-tenant move section.",
        )
    if plugin:
        for ws_id in ("payer_auth", "wallets", "cim_to_tms"):
            if ws_id in found:
                add(
                    ws_id,
                    [],
                    "Plugin swap: the replacement plugin's settings carry this; no custom code."
                    + (f" Existing stored profiles still need the {DATA_TRANSFER}." if ws_id == "cim_to_tms" else ""),
                )
    takes_payments = product in PAYMENT_PRODUCTS or plugin or (
        bool(companion_ids & {"CIM", "ARB"}) and product != "Accept Customer"
    )
    if takes_payments:
        add("anet_refund_only", where("anet_refund_only"))
    return [found[ws] for ws in ORDER if ws in found]


def plugin_reads_gateway_name(row: dict[str, Any]) -> bool:
    return row.get("id") == "plugin_swap" and any(GATEWAY_NAME_NOTE in str(note) for note in row.get("notes") or [])


def workstream_ids(
    product: str,
    facts: dict[str, Any] | None,
    companions: list[dict[str, Any]] | None = None,
    answers: dict[str, Any] | None = None,
) -> list[str]:
    return [row["id"] for row in detect_workstreams(product, facts, companions, answers)]


# --------------------------------------------------------------------------- rendering


def _endpoint_lines(ws_id: str, dest: str = "", facts: dict[str, Any] | None = None) -> list[str]:
    catalog = {row.get("id"): row for row in load_catalog_endpoints().get("endpoints") or []}
    lines: list[str] = []
    endpoint_ids = ENDPOINT_IDS.get(ws_id, ())
    if dest == "flex" and ws_id == "checkout":
        endpoint_ids = ("microform_session", "payment_token")
    if ws_id == "server_charge" and echeck_shown(facts) and dest != "unified_checkout":
        endpoint_ids = ("echeck_debit",)
    if ws_id == "cim_to_tms":
        blob = str((facts or {}).get("blob") or "").lower()
        if any(token in blob for token in ("shipto", "shipping", "customeraddress", "ship_to")):
            endpoint_ids = tuple(endpoint_ids) + (
                "tms_shipping_address_create",
                "tms_shipping_addresses_list",
                "tms_shipping_address_get",
                "tms_shipping_address_update",
                "tms_shipping_address_delete",
            )
    for endpoint_id in endpoint_ids:
        row = catalog.get(endpoint_id)
        if not row:
            continue
        text = f"`{row.get('method')} {row.get('path')}`"
        if text not in lines:
            lines.append(text)
    return lines


def _flow_title(flow_id: str) -> str:
    for row in load_guidance_catalog().get("flows") or []:
        if row.get("id") == flow_id:
            return str(row.get("title") or flow_id)
    return ""


def _flow_steps(flow_id: str, limit: int = 3) -> list[str]:
    """Endpoint and verification steps from the bundled flow (get_integration_flow data)."""
    for row in load_guidance_catalog().get("flows") or []:
        if row.get("id") != flow_id:
            continue
        picked: list[str] = []
        for step in row.get("steps") or []:
            text = str(step)
            if text.lower().startswith("warn that") or "{host}" in text or "{hostname}" in text:
                continue
            if re.search(r"\b(?:POST|GET|PATCH|PUT)\s+/|Verify|events", text):
                picked.append(text.replace("{env_label}", "the answered environment"))
            if len(picked) >= limit:
                break
        return picked
    return []


CHANGES = {
    "plugin_swap": [
        "Install the VAS SMB replacement plugin named under Platform plugins.",
        "Enter the merchant's VAS SMB credentials in the plugin settings (Sandbox first). No code changes inside the platform plugin.",
        "Keep the old Authorize.Net plugin installed for refunds and voids of payments taken before cutover only; turn it off for new payments.",
    ],
    "checkout": [
        "Add a server route that creates the Unified Checkout session (`POST /uc/v1/sessions`).",
        "Change the page so it stops the Authorize.Net form post or Accept.js tokenizing and mounts Unified Checkout.",
        "Add return, receipt, and cancel routes. Confirm the payment on the server by its VAS id, not by the browser return.",
    ],
    "server_charge": [
        "Replace the createTransactionRequest route with `POST /pts/v2/payments` (JSON, JWT; no merchantAuthentication block).",
        "processingInformation.capture true for a sale, false for authorize-only. Amounts are strings.",
        "Follow-on capture, refund, and void use the VAS payment id: `/captures`, `/refunds`, `/voids` or `/reversals`.",
    ],
    "cim_to_tms": [
        "Replace CIM profile calls with a TMS customer plus customer-scoped payment instruments.",
        "Manage stored customers and payment instruments with TMS REST get, update, and delete. Do not send createCustomerProfileRequest.",
        "A later charge of a saved card is a payment companion, only when that charge is shown or claimed.",
        f"Existing stored CIM profiles cannot be moved by code. They need the {DATA_TRANSFER}. "
        "Keep those customers on Authorize.Net until that transfer is done.",
    ],
    "arb_to_subscriptions": [
        "Replace ARB create, update, and cancel with a Subscriptions plan and subscription (`/rbs/v1`).",
        "Map every ARB route (create, update, cancel, status) to its Subscriptions replacement, cancel included.",
        f"Existing ARB subscriptions cannot be moved by code. They need the {DATA_TRANSFER}.",
        "Cutover: stop each ARB subscription only after its Subscriptions schedule is live, so no subscriber is billed twice.",
    ],
    "webhooks": [
        "Replace the Silent Post, Authorize.Net webhook (X-ANET-Signature), or relay handler with a VAS webhook subscription.",
        "Verify the VAS `v-c-signature` header with the digital signature key. X-ANET-Signature and v-c-signature are different schemes.",
        "Map Authorize.Net event names (net.authorize.*) and Silent Post x_response_code handling to official VAS event types.",
        "After cutover, clear the Silent Post URL and Authorize.Net webhooks in the Merchant Interface.",
    ],
    "reporting": [
        "Map each shown Authorize.Net reporting method to the related VAS reporting REST call. Do not collapse every reporting call onto Transaction Search.",
        "getTransactionDetails: `GET /tss/v2/transactions/{id}`.",
        "getTransactionList, getUnsettledTransactionList, and getTransactionListForCustomer: `POST /tss/v2/searches`.",
        "getSettledBatchList and getBatchStatistics: `GET /reporting/v3/payment-batch-summaries`. Use Payment Batch Detail or Processor Settlement Detail report classes when a report download is required.",
        "Search by VAS id or clientReferenceInformation.code. An Authorize.Net transId is not a VAS id.",
        "Do not treat `/pts/v1/transaction-batches` as the Authorize.Net settled-batch list.",
    ],
    "pay_by_link": ["Recreate buttons, links, and QR codes as Pay by Link URLs."],
    "wallets": ["Offer Apple Pay and Google Pay through the replacement checkout's allowedPaymentTypes. Wallet enrollment is a merchant step."],
    "payer_auth": ["Keep 3-D Secure on the replacement path. Unified Checkout can run Payer Authentication; do not drop it."],
    "virtual_terminal": ["Staff key phone and mail orders in the VAS SMB Virtual Terminal. No code."],
    "partner_onboarding": [
        "Keep `clientReferenceInformation.partner.solutionId` as a placeholder until the partner supplies the value.",
        "Each merchant gets its own VAS SMB credentials. Change the per-merchant credential store and the onboarding screen to collect VAS SMB credentials (JWT key material), not an Authorize.Net login and transaction key.",
        "Move merchants on their own schedule; there is no dual run per merchant.",
    ],
    "anet_refund_only": [
        "Payments taken on Authorize.Net are refunded, voided, or captured on Authorize.Net, also after cutover.",
        "Keep only refundTransaction/voidTransaction (and a prior-auth capture of an open Authorize.Net authorization) on Authorize.Net until the refund window for the last Authorize.Net payment closes, then retire it.",
        "New payments never go to Authorize.Net. This is not a dual run.",
    ],
}

SANDBOX_CHECKS = {
    "plugin_swap": [
        "Install the replacement on a staging store, enter VAS SMB Sandbox credentials, and place a test order.",
        "Refund a test order taken before the swap through the old Authorize.Net plugin.",
    ],
    "checkout": [
        "Session created. Checkout mounted from clientLibrary and clientLibraryIntegrity.",
        "Approval and decline judged with the response-code guide; cancel returns to the cancel route.",
    ],
    "server_charge": [
        "Sale or authorization returns AUTHORIZED; a decline returns DECLINED.",
        "Capture, refund, and void succeed against the VAS payment id.",
    ],
    "cim_to_tms": [
        "TMS customer and customer-scoped payment instrument manage calls succeed: add, get, update, and delete.",
        "No createCustomerProfileRequest remains in the new path. No charge unless a payment product is also shown.",
    ],
    "arb_to_subscriptions": [
        "Plan and subscription created; cancel route cancels the Subscriptions subscription.",
        "rbs.subscriptions.charge.* events arrive and v-c-signature verifies.",
    ],
    "webhooks": [
        "Webhook subscription created with healthCheckUrl and auto-activated.",
        "A test event arrives and v-c-signature verifies; an altered body is rejected.",
    ],
    "reporting": [
        "`GET /tss/v2/transactions/{id}` returns the Sandbox payment for a shown getTransactionDetails call.",
        "`POST /tss/v2/searches` finds the Sandbox payments by clientReferenceInformation.code.",
        "`GET /reporting/v3/payment-batch-summaries` returns Sandbox batch sales and refunds for a shown settled-batch or batch-statistics call.",
    ],
    "pay_by_link": ["A Sandbox payment link opens and pays."],
    "wallets": ["Wallet buttons show in the Sandbox checkout when the merchant enrolled them."],
    "payer_auth": ["A Sandbox 3-D Secure challenge completes."],
    "virtual_terminal": ["Staff key a Sandbox payment in the Virtual Terminal."],
    "partner_onboarding": ["A Sandbox merchant onboarded with VAS SMB credentials takes a test payment."],
    "anet_refund_only": [
        "A refund or void of a payment taken on Authorize.Net before cutover still works on Authorize.Net.",
        "`check_replacement` finds no new Authorize.Net charge path.",
    ],
}


def workstream_sections(
    workstreams: list[dict[str, Any]],
    questions: list[dict[str, Any]],
    facts: dict[str, Any] | None = None,
    dest: str = "",
) -> list[str]:
    """Markdown for the plan's workstream sections."""
    facts = facts or {}
    lines = ["", "## Workstreams", ""]
    if not workstreams:
        lines.append("- No Authorize.Net workstream found in the excerpts. Nothing to move from this code.")
        return lines
    lines.append(
        "Each workstream lists what changes, where its signals were found (path:line), the VAS endpoints "
        "from the bundled catalog, its own open questions, and its Sandbox checks."
    )
    for index, row in enumerate(workstreams, start=1):
        ws_id = row["id"]
        title = row["title"]
        if dest == "flex" and ws_id == "checkout":
            title = "Checkout to Flex"
        lines.extend(["", f"### {index}. {title} (`{ws_id}`)", ""])
        for note in row.get("notes") or []:
            lines.append(f"- Note: {note}")
        lines.append("- What changes:")
        changes = CHANGES.get(ws_id, [])
        if dest == "flex" and ws_id == "checkout":
            changes = [
                "Add a server route that creates the Flex session (`POST /microform/v2/sessions`).",
                "Change the page so it stops the Authorize.Net form post or Accept.js tokenizing and mounts Flex Microform fields.",
                "Add return, receipt, and cancel routes. Confirm the payment on the server by its VAS id, not by the browser return.",
            ]
        if ws_id == "server_charge" and echeck_shown(facts) and dest != "unified_checkout":
            changes = [
                "Replace the bank-account debit route with `POST /pts/v2/payments` (JSON, JWT; no merchantAuthentication block).",
                "Set paymentInformation.paymentType.name to check. Send routing number, account number, and account type from the code or an answer.",
                "This is a direct eCheck debit, not a card sale. A successful debit example returns PENDING.",
            ]
        for change in changes:
            lines.append(f"  - {change}")
        if ws_id == "plugin_swap" and plugin_reads_gateway_name(row):
            lines.append(
                "  - The platform swap is configuration. The app code that reads the gateway name (Found in, below) "
                "is code and changes with it."
            )
        elif ws_id == "plugin_swap":
            lines.append("  - No code questions and no `check_replacement` gate: the swap is configuration.")
        found_at = format_locations(row.get("locations") or [])
        lines.append(f"- Found in: {found_at}" if found_at else "- Found in: (no line-level signal in the excerpts)")
        endpoints = _endpoint_lines(ws_id, dest=dest, facts=facts)
        if endpoints:
            lines.append("- VAS endpoints: " + ", ".join(endpoints))
        flow = FLOWS.get(ws_id)
        if dest == "flex" and ws_id == "checkout":
            flow = "flex_token_payment"
        if ws_id == "server_charge" and echeck_shown(facts) and dest != "unified_checkout":
            flow = "echeck_debit"
        if flow and _flow_title(flow):
            lines.append(f"- Flow: `get_integration_flow` with `{flow}` ({_flow_title(flow)})")
            for step in _flow_steps(flow):
                lines.append(f"  - {step}")
        own = [q for q in questions if QUESTION_WORKSTREAM.get(str(q.get("id"))) == ws_id]
        if ws_id == "arb_to_subscriptions":
            ack = [q for q in questions if str(q.get("id")) == "cim_arb_manual_move_ack"]
            for item in ack:
                if item not in own:
                    own.append(item)
        if own:
            lines.append("- Open questions: " + ", ".join(f"`{q['id']}`" for q in own))
        elif ws_id != "plugin_swap":
            lines.append("- Open questions: none for this workstream.")
        lines.append("- Sandbox checks:")
        checks = SANDBOX_CHECKS.get(ws_id, [])
        if ws_id == "server_charge" and echeck_shown(facts) and dest != "unified_checkout":
            checks = [
                "Debit returns PENDING or the decline the response-code guide names. PENDING is not a card AUTHORIZED status.",
                "Routing, account, amount, and currency come from the code or an answer. Do not invent those values.",
            ]
        for check in checks:
            lines.append(f"  - {check}")
    return lines


def files_lines(workstreams: list[dict[str, Any]], facts: dict[str, Any] | None = None) -> list[str]:
    """Real scanned paths per workstream (path:line), never invented."""
    lines: list[str] = []
    for row in workstreams:
        paths: dict[str, list[int]] = {}
        for loc in row.get("locations") or []:
            paths.setdefault(str(loc["path"]), [])
            if loc["line"] not in paths[str(loc["path"])]:
                paths[str(loc["path"])].append(int(loc["line"]))
        if not paths:
            continue
        shown = ", ".join(
            f"`{path}` (lines {', '.join(str(n) for n in sorted(nums))})" for path, nums in paths.items()
        )
        lines.append(f"- `{row['id']}`: {shown}")
    return lines

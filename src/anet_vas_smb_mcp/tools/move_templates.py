"""Placeholder templates for refund-window, TMS, subscriptions, webhooks, MLE, and IDs.

Skeletons only. No secrets, no live hosts filled in, no payment send.
"""

from __future__ import annotations

from anet_vas_smb_mcp.utils.untrusted import quote_untrusted

_LANG = {
    "python": "python",
    "py": "python",
    "javascript": "javascript",
    "js": "javascript",
    "node": "javascript",
    "nodejs": "javascript",
    "typescript": "javascript",
    "ts": "javascript",
    "php": "php",
    "csharp": "csharp",
    "c#": "csharp",
    "dotnet": "csharp",
    "dotnet_framework": "csharp",
    "dotnet_standard": "csharp",
    ".net": "csharp",
    "java": "java",
    "ruby": "ruby",
    "go": "go",
    "golang": "go",
}

_KNOWN = ("python", "javascript", "php", "csharp", "java", "ruby", "go")
_VERIFY = "Verify v-c-signature HMAC and replay window before accepting"


def _lang(language: str) -> str | None:
    return _LANG.get((language or "").strip().lower())


def _fence(language: str, skeletons: dict[str, str]) -> str:
    key = _lang(language)
    shown = (language or "").strip() or "unanswered"
    if key is None or key not in skeletons:
        known = ", ".join(_KNOWN)
        return (
            f"\nNo {quote_untrusted(shown)} skeleton is in this template. "
            f"Ask for one of: {known}. Do not default to Python.\n"
        )
    return f"\n```{key}\n{skeletons[key].rstrip()}\n```\n"


def webhook_verifier_template(language: str) -> str:
    skeletons = {
        "python": (
            "import os\n\n"
            "def handle_webhook(headers, body):\n"
            "    secret = os.environ['VAS_SMB_WEBHOOK_SECRET']\n"
            "    signature = headers.get('v-c-signature', '')\n"
            "    # Verify v-c-signature with the current secret, then the previous secret during rotation.\n"
            "    # Reject a timestamp outside the replay window before parsing the body.\n"
            "    if not secret or not signature or not body:\n"
            "        raise ValueError('webhook refused')\n"
            f"    raise NotImplementedError('{_VERIFY}')\n"
        ),
        "javascript": (
            "function handleWebhook(headers, body) {\n"
            "  const secret = process.env.VAS_SMB_WEBHOOK_SECRET;\n"
            "  const signature = headers['v-c-signature'] || '';\n"
            "  // Verify v-c-signature with the current secret, then the previous secret during rotation.\n"
            "  // Reject a timestamp outside the replay window before parsing the body.\n"
            "  if (!secret || !signature || !body) throw new Error('webhook refused');\n"
            f"  throw new Error('{_VERIFY}');\n"
            "}\n"
        ),
        "php": (
            "function handle_webhook(array $headers, string $body): array {\n"
            "    $secret = getenv('VAS_SMB_WEBHOOK_SECRET');\n"
            "    $signature = $headers['v-c-signature'] ?? '';\n"
            "    // Verify v-c-signature with the current secret, then the previous secret during rotation.\n"
            "    // Reject a timestamp outside the replay window before parsing the body.\n"
            "    if ($secret === false || $signature === '' || $body === '') {\n"
            "        throw new RuntimeException('webhook refused');\n"
            "    }\n"
            f"    throw new RuntimeException('{_VERIFY}');\n"
            "}\n"
        ),
        "csharp": (
            "static object HandleWebhook(IDictionary<string, string> headers, string body)\n"
            "{\n"
            "    var secret = Environment.GetEnvironmentVariable(\"VAS_SMB_WEBHOOK_SECRET\");\n"
            "    headers.TryGetValue(\"v-c-signature\", out var signature);\n"
            "    // Verify v-c-signature with the current secret, then the previous secret during rotation.\n"
            "    // Reject a timestamp outside the replay window before parsing the body.\n"
            "    if (string.IsNullOrEmpty(secret) || string.IsNullOrEmpty(signature) || string.IsNullOrEmpty(body))\n"
            "        throw new InvalidOperationException(\"webhook refused\");\n"
            f"    throw new NotImplementedException(\"{_VERIFY}\");\n"
            "}\n"
        ),
        "java": (
            "static Map<String, Object> handleWebhook(Map<String, String> headers, String body) {\n"
            "    String secret = System.getenv(\"VAS_SMB_WEBHOOK_SECRET\");\n"
            "    String signature = headers.getOrDefault(\"v-c-signature\", \"\");\n"
            "    // Verify v-c-signature with the current secret, then the previous secret during rotation.\n"
            "    // Reject a timestamp outside the replay window before parsing the body.\n"
            "    if (secret == null || secret.isEmpty() || signature.isEmpty() || body == null || body.isEmpty()) {\n"
            "        throw new IllegalArgumentException(\"webhook refused\");\n"
            "    }\n"
            f"    throw new UnsupportedOperationException(\"{_VERIFY}\");\n"
            "}\n"
        ),
        "ruby": (
            "def handle_webhook(headers, body)\n"
            "  secret = ENV['VAS_SMB_WEBHOOK_SECRET']\n"
            "  signature = headers['v-c-signature'].to_s\n"
            "  # Verify v-c-signature with the current secret, then the previous secret during rotation.\n"
            "  # Reject a timestamp outside the replay window before parsing the body.\n"
            "  raise 'webhook refused' if secret.to_s.empty? || signature.empty? || body.to_s.empty?\n"
            f"  raise NotImplementedError, '{_VERIFY}'\n"
            "end\n"
        ),
        "go": (
            "func handleWebhook(headers map[string]string, body string) error {\n"
            "    secret := os.Getenv(\"VAS_SMB_WEBHOOK_SECRET\")\n"
            "    signature := headers[\"v-c-signature\"]\n"
            "    // Verify v-c-signature with the current secret, then the previous secret during rotation.\n"
            "    // Reject a timestamp outside the replay window before parsing the body.\n"
            "    if secret == \"\" || signature == \"\" || body == \"\" {\n"
            "        return errors.New(\"webhook refused\")\n"
            "    }\n"
            f"    return errors.New(\"{_VERIFY}\")\n"
            "}\n"
        ),
    }
    return (
        "# Template: webhook_verifier\n\n"
        "Replace Silent Post and Relay Response with a VAS webhook handler. "
        "Verify `v-c-signature` with the webhook secret, rotate keys without dropping the previous key "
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
        + _fence(language, skeletons)
    )


def anet_refund_only_guard_template(language: str) -> str:
    skeletons = {
        "python": (
            "ALLOWED = {'refundTransaction', 'voidTransaction'}\n\n"
            "def authorize_net_follow_on(transaction_type, trans_id):\n"
            "    if transaction_type not in ALLOWED:\n"
            "        raise ValueError('New sales stay on VAS SMB. This wrapper is refund or void only.')\n"
            "    return {'anet_trans_id': trans_id, 'action': transaction_type}\n"
        ),
        "javascript": (
            "function authorizeNetFollowOn(transactionType, transId) {\n"
            "  const allowed = new Set(['refundTransaction', 'voidTransaction']);\n"
            "  if (!allowed.has(transactionType)) {\n"
            "    throw new Error('New sales stay on VAS SMB. This wrapper is refund or void only.');\n"
            "  }\n"
            "  return { anetTransId: transId, action: transactionType };\n"
            "}\n"
        ),
        "php": (
            "function authorize_net_follow_on(string $transactionType, string $transId): array {\n"
            "    $allowed = ['refundTransaction', 'voidTransaction'];\n"
            "    if (!in_array($transactionType, $allowed, true)) {\n"
            "        throw new RuntimeException('New sales stay on VAS SMB. This wrapper is refund or void only.');\n"
            "    }\n"
            "    return ['anet_trans_id' => $transId, 'action' => $transactionType];\n"
            "}\n"
        ),
        "csharp": (
            "static object AuthorizeNetFollowOn(string transactionType, string transId)\n"
            "{\n"
            "    var allowed = new HashSet<string> { \"refundTransaction\", \"voidTransaction\" };\n"
            "    if (!allowed.Contains(transactionType))\n"
            "        throw new InvalidOperationException(\"New sales stay on VAS SMB. This wrapper is refund or void only.\");\n"
            "    return new { anetTransId = transId, action = transactionType };\n"
            "}\n"
        ),
        "java": (
            "static Map<String, String> authorizeNetFollowOn(String transactionType, String transId) {\n"
            "    Set<String> allowed = Set.of(\"refundTransaction\", \"voidTransaction\");\n"
            "    if (!allowed.contains(transactionType)) {\n"
            "        throw new IllegalArgumentException(\"New sales stay on VAS SMB. This wrapper is refund or void only.\");\n"
            "    }\n"
            "    return Map.of(\"anetTransId\", transId, \"action\", transactionType);\n"
            "}\n"
        ),
        "ruby": (
            "def authorize_net_follow_on(transaction_type, trans_id)\n"
            "  allowed = ['refundTransaction', 'voidTransaction']\n"
            "  unless allowed.include?(transaction_type)\n"
            "    raise 'New sales stay on VAS SMB. This wrapper is refund or void only.'\n"
            "  end\n"
            "  { anet_trans_id: trans_id, action: transaction_type }\n"
            "end\n"
        ),
        "go": (
            "func authorizeNetFollowOn(transactionType, transId string) (map[string]string, error) {\n"
            "    allowed := map[string]bool{\"refundTransaction\": true, \"voidTransaction\": true}\n"
            "    if !allowed[transactionType] {\n"
            "        return nil, errors.New(\"New sales stay on VAS SMB. This wrapper is refund or void only.\")\n"
            "    }\n"
            "    return map[string]string{\"anetTransId\": transId, \"action\": transactionType}, nil\n"
            "}\n"
        ),
    }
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
        + _fence(language, skeletons)
    )


def cim_to_tms_template(language: str) -> str:
    skeletons = {
        "python": (
            "def stored_customer(anet_customer_profile_id, vas_customer_id, vas_instrument_id):\n"
            "    # Existing profiles move only through the official PCI-compliant data transfer.\n"
            "    if vas_customer_id and vas_instrument_id:\n"
            "        return {'tms_customer_id': vas_customer_id, 'tms_instrument_id': vas_instrument_id}\n"
            "    return {'anet_customer_profile_id': anet_customer_profile_id}\n"
        ),
        "javascript": (
            "function storedCustomer(anetCustomerProfileId, vasCustomerId, vasInstrumentId) {\n"
            "  // Existing profiles move only through the official PCI-compliant data transfer.\n"
            "  if (vasCustomerId && vasInstrumentId) {\n"
            "    return { tmsCustomerId: vasCustomerId, tmsInstrumentId: vasInstrumentId };\n"
            "  }\n"
            "  return { anetCustomerProfileId };\n"
            "}\n"
        ),
        "php": (
            "function stored_customer(string $anetCustomerProfileId, ?string $vasCustomerId, ?string $vasInstrumentId): array {\n"
            "    // Existing profiles move only through the official PCI-compliant data transfer.\n"
            "    if ($vasCustomerId && $vasInstrumentId) {\n"
            "        return ['tms_customer_id' => $vasCustomerId, 'tms_instrument_id' => $vasInstrumentId];\n"
            "    }\n"
            "    return ['anet_customer_profile_id' => $anetCustomerProfileId];\n"
            "}\n"
        ),
        "csharp": (
            "static object StoredCustomer(string anetCustomerProfileId, string vasCustomerId, string vasInstrumentId)\n"
            "{\n"
            "    // Existing profiles move only through the official PCI-compliant data transfer.\n"
            "    if (!string.IsNullOrEmpty(vasCustomerId) && !string.IsNullOrEmpty(vasInstrumentId))\n"
            "        return new { tmsCustomerId = vasCustomerId, tmsInstrumentId = vasInstrumentId };\n"
            "    return new { anetCustomerProfileId };\n"
            "}\n"
        ),
        "java": (
            "static Map<String, String> storedCustomer(String anetCustomerProfileId, String vasCustomerId, String vasInstrumentId) {\n"
            "    // Existing profiles move only through the official PCI-compliant data transfer.\n"
            "    if (vasCustomerId != null && !vasCustomerId.isEmpty() && vasInstrumentId != null && !vasInstrumentId.isEmpty()) {\n"
            "        return Map.of(\"tmsCustomerId\", vasCustomerId, \"tmsInstrumentId\", vasInstrumentId);\n"
            "    }\n"
            "    return Map.of(\"anetCustomerProfileId\", anetCustomerProfileId);\n"
            "}\n"
        ),
        "ruby": (
            "def stored_customer(anet_customer_profile_id, vas_customer_id, vas_instrument_id)\n"
            "  # Existing profiles move only through the official PCI-compliant data transfer.\n"
            "  if vas_customer_id && vas_instrument_id\n"
            "    return { tms_customer_id: vas_customer_id, tms_instrument_id: vas_instrument_id }\n"
            "  end\n"
            "  { anet_customer_profile_id: anet_customer_profile_id }\n"
            "end\n"
        ),
        "go": (
            "func storedCustomer(anetCustomerProfileId, vasCustomerId, vasInstrumentId string) map[string]string {\n"
            "    // Existing profiles move only through the official PCI-compliant data transfer.\n"
            "    if vasCustomerId != \"\" && vasInstrumentId != \"\" {\n"
            "        return map[string]string{\"tmsCustomerId\": vasCustomerId, \"tmsInstrumentId\": vasInstrumentId}\n"
            "    }\n"
            "    return map[string]string{\"anetCustomerProfileId\": anetCustomerProfileId}\n"
            "}\n"
        ),
    }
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
        + _fence(language, skeletons)
    )


def arb_to_subscriptions_template(language: str) -> str:
    skeletons = {
        "python": (
            "def stored_subscription(anet_subscription_id, vas_subscription_id, subscriptions_live):\n"
            "    # Keep ARB running until the official PCI-compliant data transfer finishes.\n"
            "    if subscriptions_live and vas_subscription_id:\n"
            "        return {'rbs_subscription_id': vas_subscription_id}\n"
            "    return {'anet_subscription_id': anet_subscription_id}\n"
        ),
        "javascript": (
            "function storedSubscription(anetSubscriptionId, vasSubscriptionId, subscriptionsLive) {\n"
            "  // Keep ARB running until the official PCI-compliant data transfer finishes.\n"
            "  if (subscriptionsLive && vasSubscriptionId) {\n"
            "    return { rbsSubscriptionId: vasSubscriptionId };\n"
            "  }\n"
            "  return { anetSubscriptionId };\n"
            "}\n"
        ),
        "php": (
            "function stored_subscription(string $anetSubscriptionId, ?string $vasSubscriptionId, bool $subscriptionsLive): array {\n"
            "    // Keep ARB running until the official PCI-compliant data transfer finishes.\n"
            "    if ($subscriptionsLive && $vasSubscriptionId) {\n"
            "        return ['rbs_subscription_id' => $vasSubscriptionId];\n"
            "    }\n"
            "    return ['anet_subscription_id' => $anetSubscriptionId];\n"
            "}\n"
        ),
        "csharp": (
            "static object StoredSubscription(string anetSubscriptionId, string vasSubscriptionId, bool subscriptionsLive)\n"
            "{\n"
            "    // Keep ARB running until the official PCI-compliant data transfer finishes.\n"
            "    if (subscriptionsLive && !string.IsNullOrEmpty(vasSubscriptionId))\n"
            "        return new { rbsSubscriptionId = vasSubscriptionId };\n"
            "    return new { anetSubscriptionId };\n"
            "}\n"
        ),
        "java": (
            "static Map<String, String> storedSubscription(String anetSubscriptionId, String vasSubscriptionId, boolean subscriptionsLive) {\n"
            "    // Keep ARB running until the official PCI-compliant data transfer finishes.\n"
            "    if (subscriptionsLive && vasSubscriptionId != null && !vasSubscriptionId.isEmpty()) {\n"
            "        return Map.of(\"rbsSubscriptionId\", vasSubscriptionId);\n"
            "    }\n"
            "    return Map.of(\"anetSubscriptionId\", anetSubscriptionId);\n"
            "}\n"
        ),
        "ruby": (
            "def stored_subscription(anet_subscription_id, vas_subscription_id, subscriptions_live)\n"
            "  # Keep ARB running until the official PCI-compliant data transfer finishes.\n"
            "  if subscriptions_live && vas_subscription_id\n"
            "    return { rbs_subscription_id: vas_subscription_id }\n"
            "  end\n"
            "  { anet_subscription_id: anet_subscription_id }\n"
            "end\n"
        ),
        "go": (
            "func storedSubscription(anetSubscriptionId, vasSubscriptionId string, subscriptionsLive bool) map[string]string {\n"
            "    // Keep ARB running until the official PCI-compliant data transfer finishes.\n"
            "    if subscriptionsLive && vasSubscriptionId != \"\" {\n"
            "        return map[string]string{\"rbsSubscriptionId\": vasSubscriptionId}\n"
            "    }\n"
            "    return map[string]string{\"anetSubscriptionId\": anetSubscriptionId}\n"
            "}\n"
        ),
    }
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
        + _fence(language, skeletons)
    )


def mle_middleware_template(language: str) -> str:
    skeletons = {
        "python": (
            "def wrap_request(body, mle_required):\n"
            "    # RSA is RSA-OAEP-256. Do not paste a crypto recipe.\n"
            "    if not mle_required:\n"
            "        return body\n"
            "    return {'encryptedRequest': '<JWE>'}\n\n"
            "def unwrap_response(payload):\n"
            "    if isinstance(payload, dict) and 'encryptedResponse' in payload:\n"
            "        return payload['encryptedResponse']\n"
            "    return payload\n"
        ),
        "javascript": (
            "function wrapRequest(body, mleRequired) {\n"
            "  // RSA is RSA-OAEP-256. Do not paste a crypto recipe.\n"
            "  if (!mleRequired) return body;\n"
            "  return { encryptedRequest: '<JWE>' };\n"
            "}\n\n"
            "function unwrapResponse(payload) {\n"
            "  if (payload && payload.encryptedResponse) return payload.encryptedResponse;\n"
            "  return payload;\n"
            "}\n"
        ),
        "php": (
            "function wrap_request(array $body, bool $mleRequired): array {\n"
            "    // RSA is RSA-OAEP-256. Do not paste a crypto recipe.\n"
            "    if (!$mleRequired) {\n"
            "        return $body;\n"
            "    }\n"
            "    return ['encryptedRequest' => '<JWE>'];\n"
            "}\n"
        ),
        "csharp": (
            "static object WrapRequest(object body, bool mleRequired)\n"
            "{\n"
            "    // RSA is RSA-OAEP-256. Do not paste a crypto recipe.\n"
            "    if (!mleRequired) return body;\n"
            "    return new { encryptedRequest = \"<JWE>\" };\n"
            "}\n"
        ),
        "java": (
            "static Map<String, Object> wrapRequest(Map<String, Object> body, boolean mleRequired) {\n"
            "    // RSA is RSA-OAEP-256. Do not paste a crypto recipe.\n"
            "    if (!mleRequired) return body;\n"
            "    return Map.of(\"encryptedRequest\", \"<JWE>\");\n"
            "}\n"
        ),
        "ruby": (
            "def wrap_request(body, mle_required)\n"
            "  # RSA is RSA-OAEP-256. Do not paste a crypto recipe.\n"
            "  return body unless mle_required\n"
            "  { encryptedRequest: '<JWE>' }\n"
            "end\n"
        ),
        "go": (
            "func wrapRequest(body map[string]any, mleRequired bool) map[string]any {\n"
            "    // RSA is RSA-OAEP-256. Do not paste a crypto recipe.\n"
            "    if !mleRequired {\n"
            "        return body\n"
            "    }\n"
            "    return map[string]any{\"encryptedRequest\": \"<JWE>\"}\n"
            "}\n"
        ),
    }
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
        + _fence(language, skeletons)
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
    skeletons = {
        "python": (
            "import os\n\n"
            "HOST = 'https://apitest.visaacceptance.com'\n"
            "PATH = '/reporting/v3/report-definitions'\n"
            "merchant_id = os.environ['VAS_SMB_MERCHANT_ID']\n"
            "# Load the answered JWT form key material from the environment.\n"
            "# Sign one GET JWT. request-method is get. No digest on this empty GET.\n"
            "# Print pass or fail. Do not print the secret, the P12 password, or the JWT.\n"
            "# Refuse Production.\n"
        ),
        "javascript": (
            "const host = 'https://apitest.visaacceptance.com';\n"
            "const path = '/reporting/v3/report-definitions';\n"
            "const merchantId = process.env.VAS_SMB_MERCHANT_ID;\n"
            "// Load the answered JWT form key material from the environment.\n"
            "// Sign one GET JWT. request-method is get. No digest on this empty GET.\n"
            "// Print pass or fail. Do not print the secret, the P12 password, or the JWT.\n"
            "// Refuse Production.\n"
        ),
        "php": (
            "function sandbox_smoke(): void {\n"
            "    $host = 'https://apitest.visaacceptance.com';\n"
            "    $path = '/reporting/v3/report-definitions';\n"
            "    $merchantId = getenv('VAS_SMB_MERCHANT_ID');\n"
            "    // Load the answered JWT form key material from the environment.\n"
            "    // Sign one GET JWT. request-method is get. No digest on this empty GET.\n"
            "    // Print pass or fail. Do not print the secret, the P12 password, or the JWT.\n"
            "    // Refuse Production.\n"
            "}\n"
        ),
        "csharp": (
            "static void SandboxSmoke()\n"
            "{\n"
            "    var host = \"https://apitest.visaacceptance.com\";\n"
            "    var path = \"/reporting/v3/report-definitions\";\n"
            "    var merchantId = Environment.GetEnvironmentVariable(\"VAS_SMB_MERCHANT_ID\");\n"
            "    // Load the answered JWT form key material from the environment.\n"
            "    // Sign one GET JWT. request-method is get. No digest on this empty GET.\n"
            "    // Print pass or fail. Do not print the secret, the P12 password, or the JWT.\n"
            "    // Refuse Production.\n"
            "}\n"
        ),
        "java": (
            "static void sandboxSmoke() {\n"
            "    String host = \"https://apitest.visaacceptance.com\";\n"
            "    String path = \"/reporting/v3/report-definitions\";\n"
            "    String merchantId = System.getenv(\"VAS_SMB_MERCHANT_ID\");\n"
            "    // Load the answered JWT form key material from the environment.\n"
            "    // Sign one GET JWT. request-method is get. No digest on this empty GET.\n"
            "    // Print pass or fail. Do not print the secret, the P12 password, or the JWT.\n"
            "    // Refuse Production.\n"
            "}\n"
        ),
        "ruby": (
            "def sandbox_smoke\n"
            "  host = 'https://apitest.visaacceptance.com'\n"
            "  path = '/reporting/v3/report-definitions'\n"
            "  merchant_id = ENV['VAS_SMB_MERCHANT_ID']\n"
            "  # Load the answered JWT form key material from the environment.\n"
            "  # Sign one GET JWT. request-method is get. No digest on this empty GET.\n"
            "  # Print pass or fail. Do not print the secret, the P12 password, or the JWT.\n"
            "  # Refuse Production.\n"
            "end\n"
        ),
        "go": (
            "func sandboxSmoke() {\n"
            "    host := \"https://apitest.visaacceptance.com\"\n"
            "    path := \"/reporting/v3/report-definitions\"\n"
            "    merchantId := os.Getenv(\"VAS_SMB_MERCHANT_ID\")\n"
            "    // Load the answered JWT form key material from the environment.\n"
            "    // Sign one GET JWT. request-method is get. No digest on this empty GET.\n"
            "    // Print pass or fail. Do not print the secret, the P12 password, or the JWT.\n"
            "    // Refuse Production.\n"
            "}\n"
        ),
    }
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
        + _fence(language, skeletons)
    )


NEW_TEMPLATES = {
    "webhook_verifier": webhook_verifier_template,
    "anet_refund_only_guard": anet_refund_only_guard_template,
    "cim_to_tms": cim_to_tms_template,
    "arb_to_subscriptions": arb_to_subscriptions_template,
    "mle_middleware": mle_middleware_template,
}

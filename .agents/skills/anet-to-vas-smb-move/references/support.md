# Support triage

Open this reference when a merchant, developer, or support person reports a problem during or after the move. It is guidance only. This MCP does not send a payment, a refund, or a void.

## Route the symptom

1. Call `troubleshoot_integration` with the symptom in the user's own words. The tool scores the text against its topics and returns the best topic, up to three other candidate topics, and official doc links. It does not repeat the user's text.
2. When nothing matches, the tool lists every topic id with a one-line description. Pick one with the user and call again with that id.
3. The prompt `troubleshoot_vas_smb` routes the same way and names the follow-up tools for the matched topic.
4. Do not paste secret values from the user's message into any reply or tool call. Point at the file and line instead.

## Common support topics

| Topic id | What it covers |
| --- | --- |
| `anet_refund_after_cutover` | A payment taken on Authorize.Net is refunded or voided on Authorize.Net (Merchant Interface or `refundTransaction`), never through VAS. A VAS payment is refunded on VAS. |
| `recurring_not_charging` | ARB still active, VAS Subscriptions not created, or the official PCI-compliant data transfer not done. Keep existing subscribers on Authorize.Net until the transfer is done. Never run ARB and VAS Subscriptions for the same customer at once (double billing). Check both systems. |
| `jwt_auth_requested` | This guide uses JWT only. Create JWT keys in the VAS SMB portal and follow `get_auth_guidance`. |
| `anet_host_still_in_use` | Code still calls an Authorize.Net host after cutover, so new payments go to the Authorize.Net account. |
| `wrong_host`, `http_401`, `auth_mismatch` | Host or environment mix, JWT claim, digest, clock, and key problems. |
| `capture_context_expiry`, `session_400`, `flex_uc_mixup` | Unified Checkout session expiry, targetOrigins mismatch, session field errors, and widget mixups. |
| `webhook_signature` | VAS `v-c-signature` and Authorize.Net `X-ANET-Signature` are separate schemes with separate secrets. |

## Related tools

- `get_integration_flow` with flow `refund` shows where a refund goes, by the system that took the payment.
- `map_anet_concept` resolves `refund`, `refundTransaction`, `void`, and customer profiles. A non-JWT auth request is answered with JWT only.
- `get_response_code_guide` puts the rows asked about first and gives a next step per status.
- `write_discovery_report` with audience `support` adds support notes: where old refunds go, the host for each environment, hardcoded credentials by file and line (never the value), and Authorize.Net hosts still in code.
- `get_environment_guide` with `topic=hosts` lists the Sandbox and Production hosts and portals.

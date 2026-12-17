# SIM sandbox demo

Cloudflare Worker that serves a sandbox Authorize.Net SIM checkout. The MCP reads this folder. It does not send the payment.

The Worker signs the SIM fingerprint with the sandbox Signature Key. The browser never receives that key. The form posts to `https://test.authorize.net/gateway/transact.dll`.

Follow `RUNBOOK.md` to deploy this folder from GitHub, run the SIM sale, call the guidance MCP, and later push the Unified Checkout replacement.

Secrets stay in `.dev.vars` locally and in Worker secrets on Cloudflare. Do not commit them.

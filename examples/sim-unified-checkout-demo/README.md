# SIM sandbox demo

Cloudflare Worker that serves a sandbox Authorize.Net SIM checkout. This folder is a test fixture for SIM → Unified Checkout. The catalog holds products and methods. The MCP may read excerpts a client passes from this folder. It does not embed this folder's setup, secrets, or sample values, and it does not send the payment. Inventory of this folder names product `SIM` and destination Unified Checkout.

The Worker signs the SIM fingerprint with the sandbox Signature Key. The browser never receives that key. The form posts to `https://test.authorize.net/gateway/transact.dll`.

Follow `RUNBOOK.md` to run this folder locally, scan it with the guidance MCP, test the Unified Checkout replacement, record the demo, and publish later if needed.

Secrets stay in `.dev.vars` locally and in Worker secrets on Cloudflare. Do not commit them.

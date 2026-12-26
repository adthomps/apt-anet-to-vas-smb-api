# SIM sandbox demo

Cloudflare Worker that serves a sandbox Authorize.Net SIM checkout. This folder is an in-repo local test fixture for SIM → Unified Checkout. It is not the sample-demo set. Sample demos live only at https://github.com/adthomps/anet-demo-samples, including the SIM sample at https://github.com/adthomps/anet-demo-samples/tree/main/sim-sandbox-demo. The catalog holds products and methods. The MCP may read excerpts a client passes from this folder. It does not embed this folder's setup, secrets, or sample values, and it does not send the payment. Inventory of this folder names product `SIM` and destination Unified Checkout.

The Worker signs the SIM fingerprint with the sandbox Signature Key. The browser never receives that key. The form posts to `https://test.authorize.net/gateway/transact.dll`.

Follow `RUNBOOK.md` to exercise this fixture, scan it with the guidance MCP, test the Unified Checkout replacement, and publish later if needed. Sample-demo proof uses the GitHub sample repository, not this folder.

Secrets stay in `.dev.vars` in the working copy and in Worker secrets on Cloudflare. Do not commit them.

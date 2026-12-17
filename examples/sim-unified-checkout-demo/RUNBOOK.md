# Run the SIM demo, the MCP, and the Cloudflare deploy

This folder is the SIM source the guidance MCP reads. GitHub holds the source. Cloudflare Workers Builds deploys it. The MCP runs in Cursor. It drafts the Unified Checkout replacement. It does not deploy, and it does not send the charge.

Sandbox only. No production keys. No production charges.

## What GitHub and Cloudflare can orchestrate

| Step | Who does it |
| --- | --- |
| Hold the SIM source and the later replacement | GitHub |
| Deploy on push | Cloudflare Workers Builds |
| Sign the SIM fingerprint and later the Unified Checkout session | The Worker, using secrets stored on the Worker |
| Read this folder and draft the replacement | Cursor with `anet-vas-smb-mcp` |
| Complete the hosted payment form | A person in the browser |
| Confirm the sale | Authorize.Net sandbox merchant interface, then `https://cte.acceptance.visa.com/` |

Cloudflare and GitHub can deploy both checkouts. They do not run the MCP, and they do not click the payment form. After the MCP notes exist, an agent can write the replacement, push it, and Workers Builds can deploy it.

Worker name in the Cloudflare dashboard must match `sim-unified-checkout-demo` in `wrangler.jsonc`.

## 1. Put this folder on GitHub

From the guidance repo root, after this branch is on GitHub:

1. Create a new empty GitHub repository, for example `apt-sim-unified-checkout-demo`.
2. Copy this folder into that repository root, or keep it here and point Workers Builds at `examples/sim-unified-checkout-demo`.
3. Do not copy `.dev.vars`, `.env`, or any signature key.

A separate repository is the cleaner demo home. The folder can also stay in this repository if Workers Builds uses that root directory.

## 2. Connect Cloudflare

1. In the Cloudflare dashboard, open **Workers & Pages**.
2. Create a Worker, or import the GitHub repository.
3. Set the Worker name to `sim-unified-checkout-demo`.
4. If the Worker lives in this repository, set the Workers Builds root directory to `examples/sim-unified-checkout-demo`.
5. Build command can stay empty. Deploy command is `npx wrangler deploy`.
6. Production branch is `main`.

Workers Builds needs `package.json` to install Wrangler. The first deploy can succeed before secrets exist. `/api/health` then reports `secretsConfigured: false`, and `/api/sim-checkout` returns 503.

## 3. Add sandbox secrets

In the Worker, open **Settings**, then **Variables & Secrets**. Add these as secrets:

- `ANET_API_LOGIN_ID` — Authorize.Net sandbox API Login ID
- `ANET_SIGNATURE_KEY` — Authorize.Net sandbox Signature Key, the hex string from **API Credentials & Keys**

The SIM fingerprint uses the Signature Key. It does not send the transaction key on this hosted form.

For local `npx wrangler dev`, copy `.dev.vars.example` to `.dev.vars` and fill the same two names. Do not commit `.dev.vars`.

Do not paste those values into chat, the pull request, or the repository.

## 4. Run the SIM sale

1. Open the Worker `https` URL.
2. Confirm `/api/health` shows `secretsConfigured: true` and the sandbox gateway.
3. Choose **Continue to sandbox payment form**.
4. Complete the Authorize.Net hosted form with sandbox test payment data from the official testing material. Do not use a real card.
5. Confirm the approval in the Authorize.Net sandbox merchant interface.

The fingerprint expires. If Authorize.Net returns response code 99, generate a new form and check that the Signature Key is the current sandbox hex key.

## 5. Run the MCP against this folder

The MCP is local. Open two things in Cursor:

1. The guidance repo `apt-anet-to-vas-smb-api`, with `anet-vas-smb-mcp` turned on. Install steps are in `docs/run-and-test.md`.
2. This SIM folder, so the assistant can read `src/index.js`, `src/fingerprint.js`, `public/index.html`, and `wrangler.jsonc`.

In the guidance Cursor chat, ask the assistant to read the SIM folder and call the tools in this order:

1. `map_anet_concept` with `SIM`
2. `get_field_map` with `SIM`
3. `get_integration_flow` with flow `uc` and environment `sandbox`
4. `get_auth_guidance` with `shared_secret`
5. `get_host_inventory`
6. `get_response_code_guide`
7. `get_api_sample` with `uc_session` and environment `sandbox`
8. `draft_integration_blueprint` with style `hosted`, environment `sandbox`, auth mode `shared_secret`, focus `payments`, path mode `modify_existing`
9. `suggest_code_changes` with style `hosted`, auth mode `shared_secret`, language `node`, current stack `sim`, path mode `modify_existing`

Pass checks:

- SIM maps to Unified Checkout or Flex. Unified Checkout is the demo destination.
- The field map retires `x_login`, the Signature Key fingerprint, `x_fp_hash`, `x_fp_sequence`, `x_fp_timestamp`, and the SIM form post.
- The sandbox Unified Checkout session call is `POST /uc/v1/sessions` on `https://apitest.visaacceptance.com`.
- `targetOrigins` uses the Worker `https` URL.
- JWT is required. HTTP Signature is out.
- Optional request and response MLE is treated as required.

Save the tool output in this folder as `mcp-replacement-notes.md`. That file is the handoff for the replacement build. Do not paste secrets into it.

A prompt you can paste:

```text
Read examples/sim-unified-checkout-demo. It is a sandbox Authorize.Net SIM Worker.
Call the anet-vas-smb-mcp tools in the required order and map this SIM checkout to Unified Checkout on VAS SMB Sandbox.
Use JWT shared secret. Keep hosts separated. Do not invent endpoints.
Write the replacement notes to examples/sim-unified-checkout-demo/mcp-replacement-notes.md.
Do not send a payment.
```

If the SIM folder was copied to its own repository, change the path in that prompt.

## 6. Build the Unified Checkout replacement

Do this after the MCP notes exist. The replacement stays on the same Worker and the same GitHub repository.

The notes should say to:

- Remove the SIM form post to `https://test.authorize.net/gateway/transact.dll`.
- Add a server route that creates a Unified Checkout session with `POST /uc/v1/sessions` on `https://apitest.visaacceptance.com`.
- Sign that call with JWT. This demo uses the shared secret key pair.
- Apply the guide MLE rule before the first session call.
- Load the client library returned by the session. Initialize `VAS.UnifiedCheckout` with the capture context.
- Let Unified Checkout collect the card. The server sends the sale after the token returns.
- Use an `https` origin that matches the Worker URL.

VAS sandbox secrets for that later Worker, set the same way as the SIM secrets:

- VAS merchant id
- Shared secret key id
- Shared secret
- MLE material the sandbox merchant requires

Exact secret names come from the MCP notes and the chosen JWT form. Do not invent a production host.

After the replacement is committed and pushed, Workers Builds deploys it. Then:

1. Open the same Worker URL.
2. Complete one Unified Checkout sandbox approval and one decline.
3. Confirm both in `https://cte.acceptance.visa.com/`.

## 7. What stays manual

- Creating the sandbox accounts
- Entering Worker secrets
- Clicking through the hosted payment form
- Reading the two merchant portals
- The 15-minute executive walkthrough

No live SIM sale has been sent from this folder yet. Send one only after the Worker URL is up and the sandbox secrets are set.

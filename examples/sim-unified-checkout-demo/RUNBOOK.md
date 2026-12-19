# End-to-end local demo and test

Run this folder on the local machine. Complete the SIM sandbox sale, scan the folder with the guidance MCP, write the Unified Checkout replacement, test it on the VAS SMB sandbox, and record the result.

A Cloudflare tunnel or a deployed `workers.dev` Worker is a testing aid when Unified Checkout needs a public `https` origin. GitHub publish comes after the local test works.

Sandbox only. No production keys. No production charges.

## Where each piece runs

| Piece | Where it runs |
| --- | --- |
| SIM page and fingerprint signing | Local `wrangler dev` |
| MCP scan and replacement code | Local Codex, Claude, Grok, or Cursor |
| Unified Checkout page | Local Worker, with an `https` origin |
| Optional `https` helper | Cloudflare Quick Tunnel, or this Worker on `workers.dev` |
| Sandbox payments | Authorize.Net sandbox and VAS SMB sandbox |
| Portal proof | Authorize.Net sandbox merchant interface, then `https://cte.acceptance.visa.com/` |

Unified Checkout `targetOrigins` must contain `https` and match the page origin. `http://localhost` is not a valid Unified Checkout origin.

## 1. Prepare the local machine

1. Install the guidance MCP from `docs/run-and-test.md`.
2. Connect `anet-vas-smb-mcp` in the chosen client. The server command is the local venv Python: `.venv\Scripts\python.exe -m anet_vas_smb_mcp.server start`.
3. Copy `.dev.vars.example` to `.dev.vars`.
4. Add the Authorize.Net sandbox API Login ID and the sandbox Signature Key. The Signature Key is the hex string from **API Credentials & Keys**. Do not commit `.dev.vars`.
5. From this folder, run `npm install` and `npm test`.
6. Start `npx wrangler dev`.
7. Open `/api/health`. Pass: `secretsConfigured` is `true`.

Do not paste secret values into chat, the pull request, or the repository.

## 2. Run the SIM sandbox sale

1. Open the local page.
2. Choose **Continue to sandbox payment form**.
3. Complete the Authorize.Net hosted form with sandbox test payment data from the official testing material. Do not use a real card.
4. Confirm the approval in the Authorize.Net sandbox merchant interface.

The form posts to `https://test.authorize.net/gateway/transact.dll`. If Authorize.Net returns response code 99, generate a new form and check that the Signature Key is the current sandbox hex key.

## 3. Scan this folder and build the replacement

Open the guidance repo and this folder in Codex, Claude, Grok, or Cursor. Ask the assistant to read these files and call the MCP tools:

- `src/index.js`
- `src/fingerprint.js`
- `public/index.html`
- `wrangler.jsonc`

Tool order:

1. `get_guidance_identity`
2. `inventory_anet_integration` or `gather_anet_excerpts` on this folder. Confirm Detected product `SIM` and destination Unified Checkout.
3. Ask the open questions the inventory returned. Wait. Do not assume language or JWT form.
4. `map_anet_concept` with `SIM` and the same excerpts
5. `draft_move_plan` with those answers
6. `get_field_map` with `SIM`
7. `get_integration_flow` with flow `uc` and the answered environment
8. `get_auth_guidance` with the answered JWT form
9. `get_host_inventory`
10. `get_response_code_guide`
11. `get_api_sample` with `uc_session` and the answered environment
12. `get_code_template` with `uc_session` after the required start answers
13. `draft_integration_blueprint` and `suggest_code_changes` with the same answers

Save the output as `mcp-replacement-notes.md`. Then have the same client write the Unified Checkout replacement from those notes. The MCP does not rewrite this folder by itself. Do not paste secrets into the notes.

Prompt:

```text
Read this SIM folder. It is a sandbox Authorize.Net SIM Worker.
Call the anet-vas-smb-mcp tools in the required order and map this SIM checkout to Unified Checkout on VAS SMB Sandbox.
Ask which JWT form to use: P12 certificate, shared secret key pair, or REST Client SDK. Keep hosts separated. Do not invent endpoints.
Write the replacement notes to mcp-replacement-notes.md.
Then build the Unified Checkout replacement in this folder from those notes.
Do not send a payment.
```

Pass checks:

- SIM maps to Unified Checkout.
- The field map retires the SIM login, Signature Key fingerprint, `x_fp_hash`, `x_fp_sequence`, `x_fp_timestamp`, and the SIM form post.
- The sandbox session call is `POST /uc/v1/sessions` on `https://apitest.visaacceptance.com`.
- JWT is required.
- Optional request and response MLE is treated as required.

## 4. Give Unified Checkout an `https` origin

Use the first option that works for the recording.

1. Start `npx wrangler dev --local-protocol https`. The browser may show a certificate warning.
2. If that warning is a problem, keep the Worker local and open a tunnel: `npx wrangler dev --tunnel`, or press `t` while `wrangler dev` is running. Use the printed `https://....trycloudflare.com` URL. Create a new Unified Checkout session if the tunnel restarts.
3. If the recording needs a stable public URL, deploy this Worker to `workers.dev`, set the sandbox secrets on that Worker, and use that origin. Redeploy after the replacement is written.

The session `targetOrigins` value must be the exact `https` origin used in the browser.

## 5. Test Unified Checkout

1. Add the VAS sandbox merchant id, shared secret key pair, and MLE material to `.dev.vars` for a local run, or to Worker secrets if the page is served from the deployed Worker.
2. Create the session with `POST /uc/v1/sessions` on `https://apitest.visaacceptance.com`.
3. Complete one sandbox approval and one sandbox decline with official sandbox test payment data.
4. Judge each reply with `get_response_code_guide`.
5. Confirm both results at `https://cte.acceptance.visa.com/`.

## 6. Record the demo

Record the SIM sale, the Authorize.Net sandbox portal, the MCP tool calls, the Unified Checkout sale on the `https` origin, and the VAS SMB sandbox portal. Keep secret files out of the recording.

## 7. Publish after the local test works

1. Push this folder to GitHub.
2. Connect the repository to Cloudflare Workers Builds.
3. Set the Worker name to `sim-unified-checkout-demo`.
4. If this folder stays in the guidance repository, set the Workers Builds root directory to `examples/sim-unified-checkout-demo`.
5. Deploy command: `npx wrangler deploy`.
6. Add the sandbox secrets on the Worker.
7. Confirm the deployed `https` URL runs the same checkout that already passed locally.

Keep this Worker separate from any Worker that serves Authorize.Net production traffic.

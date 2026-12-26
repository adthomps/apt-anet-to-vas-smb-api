# In-repo SIM fixture runbook

This folder is an in-repo local test fixture for SIM → Unified Checkout. It is **not** the sample-demo set. Sample demos live only at https://github.com/adthomps/anet-demo-samples. For a sample-demo SIM sale, MCP scan, replacement, Sandbox test, and recording, use https://github.com/adthomps/anet-demo-samples/tree/main/sim-sandbox-demo and `docs/sample-demo-ladder-runbook.md`.

Use this runbook only to exercise the in-repo Worker fixture. A Cloudflare tunnel or a deployed `workers.dev` Worker is a testing aid when Unified Checkout needs a public `https` origin.

Sandbox only. No production keys. No production charges.

## Where each piece runs

| Piece | Where it runs |
| --- | --- |
| SIM page and fingerprint signing | Fixture Worker (`wrangler dev`) |
| MCP scan and replacement code | An MCP client with `anet-vas-smb-mcp` connected |
| Unified Checkout page | Fixture Worker, with an `https` origin |
| Optional `https` helper | Cloudflare Quick Tunnel, or this Worker on `workers.dev` |
| Sandbox payments | Authorize.Net sandbox and VAS SMB sandbox |
| Portal proof | Authorize.Net sandbox merchant interface, then `https://cte.acceptance.visa.com/` |

Unified Checkout `targetOrigins` must contain `https` and match the page origin. `http://localhost` is not a valid Unified Checkout origin.

## 1. Prepare the fixture

1. Install the guidance MCP from `docs/run-and-test.md`.
2. Connect `anet-vas-smb-mcp` in the chosen client. From a checkout, the server command is `.venv/Scripts/python.exe -m anet_vas_smb_mcp.server start` on Windows, or the checkout venv Python on other systems.
3. Copy `.dev.vars.example` to `.dev.vars`.
4. Add the Authorize.Net sandbox API Login ID and the sandbox Signature Key. The Signature Key is the hex string from **API Credentials & Keys**. Do not commit `.dev.vars`.
5. From this folder, run `npm install` and `npm test`.
6. Start `npx wrangler dev`.
7. Open `/api/health`. Pass: `secretsConfigured` is `true`.

Do not paste secret values into chat, the pull request, or the repository.

## 2. Run the fixture SIM sandbox sale

This sale is a fixture check. It is not sample-demo proof.

1. Open the fixture page.
2. Choose **Continue to sandbox payment form**.
3. Complete the Authorize.Net hosted form with sandbox test payment data from the official testing material. Do not use a real card.
4. Confirm the approval in the Authorize.Net sandbox merchant interface.

The form posts to `https://test.authorize.net/gateway/transact.dll`. If Authorize.Net returns response code 99, generate a new form and check that the Signature Key is the current sandbox hex key.

## 3. Scan this fixture and build the replacement

Open the guidance repo and this folder in the MCP client. Ask the assistant to read these files and call the MCP tools:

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
9. `get_environment_guide` with `topic=hosts`
10. `get_response_code_guide`
11. `get_api_sample` with `uc_session` and the answered environment
12. `get_code_template` with `uc_session` after the required start answers
13. `draft_integration_blueprint` and `suggest_code_changes` with the same answers

Save the output as `mcp-replacement-notes.md`. Then have the same client write the Unified Checkout replacement from those notes. The MCP does not rewrite this folder by itself. Do not paste secrets into the notes.

Prompt:

```text
Read this SIM folder. It is an in-repo sandbox Authorize.Net SIM Worker fixture, not the sample-demo set.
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

Use the first option that works.

1. Start `npx wrangler dev --local-protocol https`. The browser may show a certificate warning.
2. If that warning is a problem, keep the Worker running and open a tunnel: `npx wrangler dev --tunnel`, or press `t` while `wrangler dev` is running. Use the printed `https://....trycloudflare.com` URL. Create a new Unified Checkout session if the tunnel restarts.
3. If a stable public URL is needed, deploy this Worker to `workers.dev`, set the sandbox secrets on that Worker, and use that origin. Redeploy after the replacement is written.

The session `targetOrigins` value must be the exact `https` origin used in the browser. Cloudflare is only for that public origin.

## 5. Test Unified Checkout

1. Add the VAS sandbox merchant id, shared secret key pair, and MLE material to `.dev.vars` for a fixture run, or to Worker secrets if the page is served from the deployed Worker.
2. Create the session with `POST /uc/v1/sessions` on `https://apitest.visaacceptance.com`.
3. Complete one sandbox approval and one sandbox decline with official sandbox test payment data.
4. Judge each reply with `get_response_code_guide`.
5. Confirm both results at `https://cte.acceptance.visa.com/`.

## 6. Record

A recording of this in-repo fixture is not sample-demo proof. Sample-demo recording uses https://github.com/adthomps/anet-demo-samples.

If this fixture is recorded, capture the SIM sale, the Authorize.Net sandbox portal, the MCP tool calls, the Unified Checkout sale on the `https` origin, and the VAS SMB sandbox portal. Keep secret files out of the recording.

## 7. Publish after the fixture test works

1. Push this folder to GitHub.
2. Connect the repository to Cloudflare Workers Builds.
3. Set the Worker name to `sim-unified-checkout-demo`.
4. If this folder stays in the guidance repository, set the Workers Builds root directory to `examples/sim-unified-checkout-demo`.
5. Deploy command: `npx wrangler deploy`.
6. Add the sandbox secrets on the Worker.
7. Confirm the deployed `https` URL runs the same checkout that already passed.

Keep this Worker separate from any Worker that serves Authorize.Net production traffic.

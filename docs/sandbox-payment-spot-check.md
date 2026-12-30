# Sandbox payment spot-check (not automated)

After the MCP ladder and the scored demo detection harness look green, an optional Sandbox sale may run. This MCP makes no authenticated VAS call and never POSTs a payment. The developer proves Sandbox keys with their own code, the official REST Client SDK, or `scripts/verify_sandbox_credentials.py --confirm yes`. `scripts/spot_check_aim_cas.py` stays placeholder-gated (exit 1 on the committed copy).

Hand results to **EDI** first (APT squad) for review; then broader APT as needed.

Sample demos live only at https://github.com/adthomps/anet-demo-samples. In-repo `examples/` folders are CI fixtures. They are not that demo set.

## When to use this checklist

1. `python -m unittest discover -s tests -v` passes (includes `tests/test_demo_detection_harness.py`).
2. `python scripts/smoke_mcp_tools.py` passes.
3. For the sample demo under review, the MCP ladder through dry-run `propose_file_writes` and `check_replacement` looks correct (ask-and-wait; no invented merchant values). Follow `docs/sample-demo-ladder-runbook.md`.
4. After required answers, write the replacement on the locked destination with placeholders for any value the answers did not supply. Follow `docs/written-replacement-path.md`. The current sample folders have no written VAS replacement. This MCP does not write that tree and does not send a payment.

## Sample demos that get a payment spot-check

| Demo | Source to point gather at | Spot-check |
|------|---------------------------|------------|
| SIM | https://github.com/adthomps/anet-demo-samples/tree/main/sim-sandbox-demo | Optional: set sandbox secrets in that demo's `.dev.vars` (never commit), run the Worker, complete one Authorize.Net Sandbox SIM sale in the hosted form, confirm in the ANET Sandbox merchant UI. Later VAS Unified Checkout Sandbox sale only after answers, a written replacement, and secrets entered for that run. See `docs/written-replacement-path.md`. |
| DPM | https://github.com/adthomps/anet-demo-samples/tree/main/dpm-sandbox-demo | Same pattern as SIM. Card fields stay on the merchant page until the Authorize.Net form post. |
| AIM | https://github.com/adthomps/anet-demo-samples/tree/main/aim-sandbox-demo | Optional AIM Sandbox sale in that demo. Do not send from the MCP. |
| ANET API | https://github.com/adthomps/anet-demo-samples/tree/main/anet-api-sandbox-demo | Optional JSON `createTransactionRequest` Sandbox sale in that demo. Do not send from the MCP. |
| Accept.js | https://github.com/adthomps/anet-demo-samples/tree/main/acceptjs-sandbox-demo | Optional Accept.js Sandbox tokenization + sale. |
| Accept Hosted | https://github.com/adthomps/anet-demo-samples/tree/main/accept-hosted-sandbox-demo | Optional Accept Hosted Sandbox sale. Unified Checkout still needs a public `https` origin after the move. |
| Accept Customer | https://github.com/adthomps/anet-demo-samples/tree/main/accept-customer-sandbox-demo | No charge. CIM profiles stay on the official PCI-compliant data transfer warning — invent no export steps. Do not invent a payment product from this folder. |
| Simple Checkout button / link / QR | the matching folder under https://github.com/adthomps/anet-demo-samples | Optional Simple Checkout Sandbox sale. Destination after the move is Pay by Link. |

Start steps, secret names, and health checks stay in that sample-demo repository. In-repo `examples/sim-unified-checkout-demo` and `examples/aim-cas-spot-check` remain CI and placeholder fixtures. They are not sample demos.

The scored harness (`tests/test_demo_detection_harness.py`) may still read in-repo examples and committed synthetics so CI does not fetch the sample-demo repository. That scorecard is not sample-demo proof.

Synthetic harness fixtures (`tests/fixtures/demo_excerpts/`, CIM/ARB/Silent Post/wallets/prompt-injection) are **detection-only**. Do not treat them as payment demos.

## Do not

- Automate VAS Sandbox or MCP-sent payments from CI or from this MCP.
- Copy demo `.dev.vars` / `.env` / `.p12` into replies, fixtures, or the catalog.
- Assume a folder named `ANET Demos` exists in CI or as a gather default.
- Name a checkout path or other local folder as the sample-demo set.
- Treat a green unittest/smoke run as a substitute for the sample-demo tool-stage ladder.
- Treat in-repo `examples/` as https://github.com/adthomps/anet-demo-samples.

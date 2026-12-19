# Human Sandbox payment spot-check (not automated)

After the MCP ladder and the scored demo detection harness look green, Adam may optionally run a **manual** Sandbox sale. This MCP never POSTs a payment. `scripts/spot_check_aim_cas.py` stays placeholder-gated (exit 1 on the committed copy).

Hand results to **EDI** first (APT squad) for review; then broader APT as needed.

## When to use this checklist

1. `python -m unittest discover -s tests -v` passes (includes `tests/test_demo_detection_harness.py`).
2. `python scripts/smoke_mcp_tools.py` passes.
3. For the demo under review, the laptop MCP ladder through dry-run `propose_file_writes` and `check_replacement` looks correct (ask-and-wait; no invented merchant values).

## Demos that get a manual payment spot-check

| Demo | Source to point gather at | Manual spot-check |
|------|---------------------------|-------------------|
| In-repo SIM Worker | `examples/sim-unified-checkout-demo` | Optional: configure local `.dev.vars` (never commit), run the Worker, complete one Authorize.Net Sandbox SIM sale in the hosted form, confirm in the ANET Sandbox merchant UI. Later VAS Unified Checkout Sandbox sale only with secrets Adam enters locally. |
| Laptop SIM (optional) | Host path Adam supplies (for example a personal `sim-sandbox-demo` checkout). Set `ANET_DEMO_SIM_HOST_PATH` only when overriding the harness locally. | Same as in-repo SIM. Never default gather to a folder named `ANET Demos`. |
| AIM Sandbox sketch | `examples/aim-cas-spot-check` | Optional: local copy with placeholders replaced; `scripts/spot_check_aim_cas.py` remains refuse-until-authorized. Do not send from MCP. |
| Accept.js / CIM trees | Laptop or toolbox path Adam supplies | Optional Accept.js Sandbox tokenization + sale in merchant UI; CIM profiles stay on the official PCI-compliant data transfer warning — invent no export steps. |
| Toolbox / Accept.js apps | Public GitHub URL or clone path Adam confirms | Product-per-route check on laptop; payment spot-check only if Adam opts in with local secrets. |

Synthetic harness fixtures (`tests/fixtures/demo_excerpts/`, CIM/ARB/Silent Post/wallets/prompt-injection) are **detection-only**. Do not treat them as payment demos.

## Do not

- Automate VAS Sandbox or MCP-sent payments from CI or from this MCP.
- Copy demo `.dev.vars` / `.env` / `.p12` into replies, fixtures, or the catalog.
- Assume a folder named `ANET Demos` exists in CI or as a gather default.
- Treat a green unittest/smoke run as a substitute for the laptop demo × tool-stage ladder.

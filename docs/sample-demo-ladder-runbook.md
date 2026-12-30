# Sample-demo ladder runbook

MCP correctness checklist against the Authorize.Net sample integrations. **Not packaging.** **Not Sandbox payment automation.** Green unittest, smoke, or the scored harness is a CI scorecard only. A green scorecard does **not** mean this ladder or Sandbox proof is done.

Sample demos live only at https://github.com/adthomps/anet-demo-samples. In-repo `examples/` folders are CI fixtures. They are not that demo set. Do not treat a checkout path, a folder name, or a client hint as the demo source.

Grounded in: `docs/sandbox-payment-spot-check.md`, `docs/written-replacement-path.md`, JWT-only auth, ask-and-wait, no invented merchant values, skill-first order, official REST SDK pointers.

## Preconditions (every session)

- [ ] Update the guidance checkout (`git pull origin main`); editable reinstall (`pip install -e .`); reload `anet-vas-smb-mcp` (one server On). Cursor: `docs/run-and-test.md`. Claude Desktop, Claude Code, or GitHub Copilot in VS Code: `docs/client-test-windows.md`.
- [ ] Call `get_guidance_identity`: JWT only (P12 / shared secret / REST Client SDK); SMB portals; locked VAS hosts; Optional MLE treated as required ahead of March 2027.
- [ ] `python -m unittest discover -s tests -v` and `scripts/smoke_mcp_tools.py` both green.
- [ ] Load router skill `skills/anet-to-vas-smb-move` (or `skill://anet-to-vas-smb-move`). Skill owns tool order; unanswered asks win over silent defaults.
- [ ] Confirm: green harness ≠ ladder done. Do **not** send payments from the MCP.

## Fixture matrix

Point `gather_anet_excerpts` at an **explicit** GitHub URL for one sample-demo folder. Never invent paths. Never assume a folder named `ANET Demos`. In-repo `examples/` folders stay out of this matrix.

| ID | Source | Expected route |
|----|--------|----------------|
| A | https://github.com/adthomps/anet-demo-samples/tree/main/sim-sandbox-demo | SIM → Unified Checkout (Flex only if UC impossible) |
| B | https://github.com/adthomps/anet-demo-samples/tree/main/dpm-sandbox-demo | DPM → Unified Checkout |
| C | https://github.com/adthomps/anet-demo-samples/tree/main/aim-sandbox-demo | AIM → Direct custom API REST |
| D | https://github.com/adthomps/anet-demo-samples/tree/main/anet-api-sandbox-demo | ANET API XML or JSON → Direct custom API REST |
| E | https://github.com/adthomps/anet-demo-samples/tree/main/acceptjs-sandbox-demo | Accept.js → Unified Checkout |
| F | https://github.com/adthomps/anet-demo-samples/tree/main/accept-hosted-sandbox-demo | Accept Hosted → Unified Checkout |
| G | https://github.com/adthomps/anet-demo-samples/tree/main/accept-customer-sandbox-demo | Accept Customer → TMS REST manage; no charge; CIM companion; payment product not invented |
| H | https://github.com/adthomps/anet-demo-samples/tree/main/simplecheckout-button-sandbox-demo | Simple Checkout → Pay by Link |
| I | https://github.com/adthomps/anet-demo-samples/tree/main/simplecheckout-link-sandbox-demo | Simple Checkout → Pay by Link |
| J | https://github.com/adthomps/anet-demo-samples/tree/main/simplecheckout-qrcode-sandbox-demo | Simple Checkout → Pay by Link |

**Minimum:** A through J through stages 0–6, plus negatives once. Stages 7 and 8 wait for answered merchant values and a developer Sandbox run. Accept Customer (G) locks to TMS REST manage; do not invent SIM, Unified Checkout, or a charge from that folder alone.

## Stages 0–8 (per fixture)

Ask-and-wait for every merchant value. Samples/silence are not answers. Keep the `scan_id` from gather or inventory. Dry-run writes only unless the developer opts in with `write_confirm=yes`, an existing `root`, and the write-confirmation dialog when the client supports elicitation.

| Stage | Tools | Pass signals |
|-------|--------|--------------|
| 0 Identity | `get_guidance_identity` | JWT-only; order includes gather → propose → check → compile |
| 1 Gather | `gather_anet_excerpts` (explicit GitHub URL) | Product matches fixture; secrets refused; empty source → ask / `needs_target`; keep `scan_id` |
| 2 Analyze | `write_discovery_report` → questionnaire when unidentified → `map_anet_concept` → ask open questions → `suggest_enhancements` | Locked destination; JWT forms only; Sandbox `apitest.visaacceptance.com`; decline `DECLINED`; open Qs stay open |
| 3 Plan / templates | `draft_move_plan` → lookup tools (`get_field_map`, `get_integration_flow`, `get_auth_guidance`, `get_environment_guide`, `get_response_code_guide`, `get_catalog_endpoint`, `get_api_sample`) → `get_code_template` → `draft_integration_blueprint` → `suggest_code_changes` | SIM uses `uc_session` not `basic_payment`; unanswered language/`jwt_form` asks; placeholders only; `rest_sdk` → official SDK pointers only (no download/vendor/version index) |
| 4 Propose | `propose_file_writes` `mode=dry_run` | Blocks while answers open; refuses `.env*` / `.dev.vars` / keys and certs / `secrets.*` / `.npmrc` / `credentials*`, git hook and CI paths, card numbers, literal keys, and leftover request-signature code; existing files need `answers.overwrite=yes` (dry run shows a diff); no sample merchant values; no invented CIM/ARB migration files |
| 5 Check | `check_replacement` | UC session checks only for UC; leftover ANET charge flagged; CIM/ARB needs `cim_arb_manual_move_ack=yes` before pass (warn only—no invented steps). Existing CIM profiles and ARB subscriptions still need the official PCI-compliant data transfer. |
| 6 Compile/test text | `get_compile_test_commands` | Commands + expected outcomes only; MCP does not run them or POST |
| 7 Written replacement | After required answers, write the replacement on the locked destination | Placeholders for unanswered values; `check_replacement` after the write. Follow `docs/written-replacement-path.md`. This stage is not done on the current sample folders |
| 8 Human Sandbox proof | Developer runs Sandbox approve, decline, capture, refund, void, and portal check | MCP does not send a payment. This stage stays undone until a developer runs it |

### Per-fixture tick box

- [ ] A 0–6  - [ ] B 0–6  - [ ] C 0–6  - [ ] D 0–6  - [ ] E 0–6
- [ ] F 0–6  - [ ] G 0–6  - [ ] H 0–6  - [ ] I 0–6  - [ ] J 0–6

Stages 7 and 8 stay unchecked until the developer answers, writes the replacement, and runs Sandbox proof.

## Negatives (once)

| Case | Expect |
|------|--------|
| Gather/propose `.env*` / `.dev.vars` / `.p12` / `.pem` / `secrets.*` / `.npmrc` | Refused; no secret contents (`appsettings*.json` is read with secret values masked) |
| No source, or hint “ANET Demos” without confirmed source | Ask / `needs_target`; no guess |
| Plan/propose/template with silent or sample amounts/origins | Stay open |
| CIM/ARB signals; check without ack | `Pass: no`; no invented steps |
| Force wrong product (SIM→`basic_payment` or AIM→UC-only checks) | Flags / not-applied; locked map wins |
| Replacement still posts ANET charge beside VAS | Flag remaining ANET path |
| Auth/plan requests a non-JWT auth mode | Refused; JWT only |
| Gather an in-repo `examples/` folder and treat it as the sample-demo set | Fail. Those folders are CI fixtures, not https://github.com/adthomps/anet-demo-samples |

- [ ] All negatives exercised once this session

## Written replacement and Sandbox proof (separate; still undone)

After stages 0–6 look green, the developer answers the open questions, writes the replacement on the locked destination, and runs human Sandbox proof. Follow `docs/written-replacement-path.md` and `docs/sandbox-payment-spot-check.md`. Do not fill `jwt_form`, `locale`, `origin`, `checkout_layout`, or other merchant values from a sample. MCP never POSTs. `scripts/spot_check_aim_cas.py` stays placeholder-gated (exit 1 on committed copy). No sample folder currently has a written VAS replacement. Sandbox proof is not done.

- [ ] Cloudflare tunnel/Worker **only** if Unified Checkout needs a public `https` origin
- [ ] Hand results to EDI first (APT squad)

## Skill-first / SDK note

- Router skill owns order and required asks; do not skip unanswered language / `jwt_form` / merchant values.
- Point merchants at official Visa Acceptance / CyberSource REST Client SDKs; do not download SDKs on tool call, vendor binaries, or ship a live version index.

## Out of scope

- Packaging / PyPI / release
- Treating harness CI green as product proof
- Invented merchant values, CIM/ARB export steps, or assumed `ANET Demos` folder
- Treating in-repo `examples/` as the sample-demo set
- Payments or compile/test execution from the MCP

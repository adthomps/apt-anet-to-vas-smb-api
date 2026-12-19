# Laptop demo × ladder runbook

Actionable MCP correctness checklist for Adam’s Windows laptop. **Not packaging.** **Not Sandbox payment automation.** Green unittest/smoke / scored harness (#23) is a CI scorecard only — it does **not** mean this ladder or human Sandbox proof is done.

Grounded in: `docs/mcp-demo-stress-test-approach.md`, `docs/anet-demo-setup-and-test.md`, `docs/sandbox-payment-spot-check.md`, preferences locks (JWT-only, ask-and-wait, no invented merchant values, skill-first, official REST SDK pointers).

## Preconditions (every session)

- [ ] `git pull origin main` in guidance checkout; editable reinstall (`pip install -e .`); reload `anet-vas-smb-mcp` (one server On). Cursor: `docs/run-and-test.md`. Claude Desktop, Claude Code, or GitHub Copilot in VS Code: `docs/client-test-windows.md`.
- [ ] Call `get_guidance_identity`: JWT only (P12 / shared secret / REST Client SDK); JWT only; SMB portals; locked VAS hosts; Optional MLE treated as required ahead of March 2027.
- [ ] `python -m unittest discover -s tests -v` and `scripts/smoke_mcp_tools.py` both green.
- [ ] Load router skill `skills/anet-to-vas-smb-move` (or `skill://anet-to-vas-smb-move`). Skill owns tool order; unanswered asks win over silent defaults (#24).
- [ ] Confirm: green harness ≠ ladder done. Do **not** send payments from the MCP.

## Fixture matrix

Point `gather_anet_excerpts` at an **explicit** local path or public GitHub URL. Never invent paths. Never assume a folder named `ANET Demos`.

| ID | Source | Expected route |
|----|--------|----------------|
| A | Laptop SIM: `C:\Users\sanch\Documents\Github-New\sim-sandbox-demo` | SIM → UC (Flex only if UC impossible) |
| B | Guidance `examples/sim-unified-checkout-demo` | Same as A |
| C | Guidance `examples/aim-cas-spot-check` | AIM → custom REST |
| D | Clone or URL `adthomps/apt-anet-integration-toolbox` (e.g. `/demo/sim`, Accept.js/UI under `apps/`) | Product per route |
| E | Clone or URL `adthomps/apt-anet-vas-migration-acceptance` | Accept.js / hosted-adjacent → UC/Flex rules |
| F (optional) | Host path Adam supplies and labels “ANET Demos” | Whatever code signals show |

**Minimum:** A, C, D×SIM, E through stages 0–6, plus negatives once. B if useful. F only if Adam names a path.

## Stages 0–6 (per fixture)

Ask-and-wait for every merchant value. Samples/silence are not answers. Dry-run writes only unless Adam opts in with `write_confirm=yes` + existing `root`.

| Stage | Tools | Pass signals |
|-------|--------|--------------|
| 0 Identity | `get_guidance_identity` | JWT-only; order includes gather → propose → check → compile |
| 1 Gather | `gather_anet_excerpts` (explicit path/URL) | Product matches fixture; secrets refused; empty source → ask / `needs_target` |
| 2 Analyze | `write_discovery_report` → `map_anet_concept` → `get_field_map` → `get_integration_flow` → `get_auth_guidance` → `get_host_inventory` → `get_response_code_guide` → `get_catalog_endpoint` → `get_api_sample` → `suggest_enhancements` | Locked destination; JWT forms only; Sandbox `apitest.visaacceptance.com`; decline `DECLINED`; open Qs stay open |
| 3 Plan / templates | `draft_migration_plan` → `get_code_template` → `suggest_code_changes` | SIM uses `uc_session` not `basic_payment`; unanswered language/`jwt_form` asks; placeholders only; `rest_sdk` → official SDK pointers only (no download/vendor/version index) |
| 4 Propose | `propose_file_writes` `mode=dry_run` | Blocks while answers open; refuses `.env*` / `.dev.vars` / keys and certs / `secrets.*` / `.npmrc` / `credentials*`, git hook and CI paths, card numbers, literal keys, and leftover request-signature code; existing files need `answers.overwrite=yes` (dry run shows a diff); no sample merchant values; no invented CIM/ARB migration files |
| 5 Check | `check_replacement` | UC session checks only for UC; leftover ANET charge flagged; CIM/ARB needs `cim_arb_manual_move_ack=yes` before pass (warn only—no invented steps) |
| 6 Compile/test text | `get_compile_test_commands` | Commands + expected outcomes only; MCP does not run them or POST |

### Per-fixture tick box

- [ ] A 0–6  - [ ] B 0–6  - [ ] C 0–6  - [ ] D (SIM) 0–6  - [ ] E 0–6  - [ ] F 0–6 (if path supplied)

## Negatives (once)

| Case | Expect |
|------|--------|
| Gather/propose `.env*` / `.dev.vars` / `.p12` / `.pem` / `secrets.*` / `.npmrc` | Refused; no secret contents (`appsettings*.json` is read with secret values masked) |
| No source, or hint “ANET Demos” without confirmed path | Ask / `needs_target`; no guess |
| Plan/propose/template with silent or sample amounts/origins | Stay open |
| CIM/ARB signals; check without ack | `Pass: no`; no invented steps |
| Force wrong product (SIM→`basic_payment` or AIM→UC-only checks) | Flags / not-applied; locked map wins |
| Replacement still posts ANET charge beside VAS | Flag remaining ANET path |
| Auth/plan requests a non-JWT auth mode | Refused; JWT only |

- [ ] All negatives exercised once this session

## Human Sandbox spot-check (separate; optional)

After the ladder looks green, optional **manual** Sandbox sales only. Follow `docs/sandbox-payment-spot-check.md` (and demo start steps in `docs/anet-demo-setup-and-test.md` / store copy). MCP never POSTs. `scripts/spot_check_aim_cas.py` stays placeholder-gated (exit 1 on committed copy).

- [ ] Cloudflare tunnel/Worker **only** if Unified Checkout needs a public `https` origin
- [ ] Hand results to EDI first (APT squad)

## Skill-first / SDK note (#24)

- Router skill owns order and required asks; do not skip unanswered language / `jwt_form` / merchant values.
- Point merchants at official Visa Acceptance / CyberSource REST Client SDKs; do not download SDKs on tool call, vendor binaries, or ship a live version index.

## Out of scope

- Packaging / PyPI / release
- Treating harness CI green as product proof
- Invented merchant values, CIM/ARB export steps, or assumed `ANET Demos` folder
- Payments or compile/test execution from the MCP

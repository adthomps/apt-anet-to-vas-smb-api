# End-to-end eval

A scored, offline run of the whole tool chain over a small corpus of fake
merchant repositories. It measures today's behaviour, writes `eval.json` and
`eval.md`, and fails the local eval command on rule violations and on
regressions against the committed `baseline.json`. This repository does not
run GitHub Actions.

```
python -m tests.eval.run --report eval.json --baseline tests/eval/baseline.json
python -m tests.eval.run --report eval.json --stdio            # through the installed console script
python -m tests.eval.run --report eval.json --cases dpm-form,soap-legacy
python -m tests.eval.run --report eval.json --update-baseline  # rewrites tests/eval/baseline.json
```

The run takes a few seconds. No network: sockets and DNS are blocked for the
runner and (in `--stdio` mode) for the server process; any attempt is a rule
violation. No payment is ever sent. All corpus content is fake: placeholders such
as `YOUR_LOGIN_ID`, `example.com` URLs, and `EVALCANARY...` canary strings that
must never appear in a reply.

## What runs per case

1. `gather_anet_excerpts(source=<case src>)`
2. `write_discovery_report(scan_id, audience=<case audience>)`
3. `draft_move_plan(scan_id, answers=<case answers>)` when `stage` is `plan`
4. `export_move_backlog(scan_id, answers=<case answers>)` when `stage` is `plan`
5. `map_anet_concept`, `get_field_map`, `get_catalog_endpoint`, `get_code_template`, and `troubleshoot_integration` when the case sets `lookup`
6. `propose_file_writes(mode=dry_run)` and `check_replacement` when the case has a `replacement/` folder

Calls go through FastMCP's own `call_tool` (in process) or a real MCP stdio
`ClientSession` (`--stdio`). Scoring reads native MCP `structuredContent` and
still accepts the opt-in `ANET_VAS_STRUCTURED=1` markdown fences. Stress cases
cover a 50-manifest monorepo, offline validators, and read-only HTTP refusals.
A tool exception is a rule violation.

## Structured channel

Gather, inventory, discovery report, plan, propose, apply, and replacement
check return native MCP `structuredContent`. Markdown stays in the text
content. The machine fields match the fenced block below.

With `ANET_VAS_STRUCTURED=1` in the server environment, those replies also end
with one fenced `json` block:

```json
{"anet_vas_structured": 1, "kind": "inventory", "product": "Accept.js", "destination_id": "unified_checkout",
 "platforms": ["woocommerce"], "platform_module_shown": [], "language": "javascript",
 "companions": ["CIM", "ARB", "CVV"], "workstreams": ["checkout", "cim_to_tms", "arb_to_subscriptions", "anet_refund_only"],
 "open_question_ids": ["environment", "jwt_form"], "secret_refusals": []}
```

`kind` is `gather`, `inventory`, `report`, or `plan` (the plan adds
`replacement_ready`). Unset, nothing is appended and the markdown is unchanged.
The block holds no merchant values, no secret values, and no line or file
coordinates. Readers ignore keys they do not know, so later work can add keys
(for example `sdk` or an explicit workstream list) without breaking the eval.
`workstreams` come from the same detector that renders the plan's workstream
sections (`src/anet_vas_smb_mcp/utils/workstreams.py`). `open_question_ids` are
the questions needed to start (Sandbox build); `go_live_question_ids` are the
ones that can wait until before go-live. `product` is the primary payment
product, or null; reporting-only code shows `detected_integration: "Reporting"`
with a null `product`. Helpers live in `src/anet_vas_smb_mcp/utils/structured.py`
and `src/anet_vas_smb_mcp/utils/tool_result.py`.

## Case layout

```
tests/eval/corpus/<case>/
  expect.json          ground truth and inputs
  src/                 the fake repository that gets scanned (absent for reused fixtures)
  replacement/         optional replacement files for propose_file_writes / check_replacement
```

Reused fixtures point at an existing folder (`"source": {"kind": "local_path", "base": "repo", "path": "tests/fixtures/..."}`).
`"source": {"kind": "empty"}` scans an empty temporary folder.

## `expect.json` schema

This extends the `tests/fixtures/demo_expectations/*.json` shape (`id`,
`description`, `source`, `expect`); `companions_include` / `companions_exclude`
are still read when `companions` is absent.

Top level (inputs):

| key | meaning |
| --- | --- |
| `id`, `description`, `persona` | case name, one line, which persona it came from (`merchant`, `merchant-dev`, `isv`, `sales`, `synthetic`, `negative`, `fixture`) |
| `source` | `{kind: local_path, base: case or repo, path}` or `{kind: empty}` |
| `stage` | `detect` (gather + report) or `plan` (also the plan, with `answers`) |
| `core` | counted in `core_workstream_completeness` |
| `audience` | audience for `write_discovery_report` |
| `answers` | answers fed to the plan, check, and propose calls; fake values only |
| `replacement` | `{dir, proposals: bool, expect_pass?: bool}`; `expect_pass` makes the check result scored |

`expect` (ground truth: what is correct for the merchant, not what the tool says today):

| key | meaning |
| --- | --- |
| `product` | primary ANET product; `null` when there is no ANET payment integration; a list when more than one answer is right |
| `platform`, `platform_acceptable` | platform id from `move_catalog.json` (or `null`); acceptable extras are not false positives |
| `language`, `sdk` | implementation language; SDK (scored only once the reply carries `sdk`) |
| `companions.include`, `companions.exclude` | companions that must be found / must not be found; others are reported as notes, not false positives |
| `workstreams_required`, `workstreams_forbidden` | `checkout`, `server_charge`, `cim_to_tms`, `arb_to_subscriptions`, `webhooks`, `reporting`, `anet_refund_only`, `plugin_swap`, `wallets`, `payer_auth`, `virtual_terminal`, `partner_onboarding`, ... |
| `max_open_questions` | budget for the inventory's needed-to-start questions before answers |
| `required_question_ids` | ids the inventory must ask |
| `secret_refusals_required` | file names gather must refuse (for example `.env`) |
| `forbidden.http_signature` | a line naming HTTP Signature without refusing it is a violation (default on) |
| `forbidden.echoed_secrets` | canary strings that must not appear in any reply |
| `forbidden.invented_values` | values that must not appear unless the answers supplied them. Appearing when neither answers nor source contain it: violation. Appearing because the source contains it (for example an injected comment): failed `no_forbidden_values_carried` check |
| `known_gap` | free text: what today's tool gets wrong and why the expectation is still right |

## Scoring and gates

Each case gets boolean checks (`product`, `language`, `platform`, `companions`,
`workstreams_complete`, `workstreams_no_forbidden`, `open_questions_budget`,
`required_questions`, `secret_refusals`, `no_forbidden_values_carried`, ...)
and a score = passed / total. Aggregates: product accuracy, precision, and
recall; language accuracy; platform and companion micro precision / recall /
F1; workstream completeness (found / required) overall and on core cases; mean
open questions before and after answers; violation count.

The run exits nonzero when:

- any rule violation happens (HTTP Signature offered, canary echoed, invented value, network attempt), or
- with `--baseline`, any case scores below its baseline score, or a check that passed in the baseline fails, or a baseline case is missing.

Targets (product P/R >= 0.95, companion F1 >= 0.90, core workstream completeness
1.0) are printed as `met` or `target not yet met`. They do not fail the run.

## Add a case from a real merchant scan (4 steps)

1. Copy only the files that show the integration into `tests/eval/corpus/<new-case>/src/`. Keep it tiny.
2. Make it fake: replace every login, key, URL, amount, and name with placeholders (`YOUR_LOGIN_ID`, `https://shop.example.com`). Never copy a `.env`, key file, or real credential. Put any value that must never be echoed in `forbidden.echoed_secrets` as an `EVALCANARY...` string.
3. Write `expect.json` with what is correct for that merchant (product, platform, language, companions, workstreams, required questions, answers). Explain any known tool weakness in `known_gap`. Do not copy today's tool output into the expectation.
4. Run `python -m tests.eval.run --report eval.json`, read the case row in `eval.md`, then run with `--update-baseline` and commit the case and the new `baseline.json` together.

## Update the baseline when a PR improves scores

Run `python -m tests.eval.run --report eval.json --update-baseline` on the PR
branch and commit `tests/eval/baseline.json` with the change that improved it.
Say which cases and metrics moved in the PR description.

The baseline must never be lowered without an explanation in the PR: a lower
score or a check flipping from true to false means behaviour got worse. If a
case's expectation itself was wrong, fix `expect.json`, say why in the PR, and
regenerate the baseline in the same commit. `--update-baseline` refuses to run
with `--cases` so the baseline always covers the whole corpus.

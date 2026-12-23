"""Offline end-to-end eval of the anet-vas-smb-mcp tool chain.

Usage (from the repository root):

    python -m tests.eval.run --report eval.json
    python -m tests.eval.run --report eval.json --baseline tests/eval/baseline.json
    python -m tests.eval.run --report eval.json --update-baseline
    python -m tests.eval.run --stdio --report eval.json      # through the installed console script
    python -m tests.eval.run --cases php-merchant-acceptjs-cim-arb,dpm-form

For each case under ``tests/eval/corpus/<case>/`` the runner calls, through
FastMCP (in process) or an MCP stdio client session:

    gather_anet_excerpts(source) -> write_discovery_report(scan_id, audience)
    -> draft_move_plan(scan_id, answers)                       (stage plan)
    -> export_move_backlog(scan_id, answers)                   (stage plan)
    -> map_anet_concept, get_field_map, get_catalog_endpoint,
       get_code_template, troubleshoot_integration             (when lookup is set)
    -> propose_file_writes(dry_run) and check_replacement       (when the case supplies a replacement)

Scoring reads native ``structuredContent`` and still accepts the opt-in
``ANET_VAS_STRUCTURED=1`` markdown fences. Stress cases cover a 50-manifest
monorepo, offline validators, and read-only HTTP refusals. No network: sockets
are blocked and any attempt is a rule violation. A tool exception is a
violation. No payment is ever sent. Exit status is nonzero on any rule
violation and, with ``--baseline``, on any regression against the committed
baseline.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CORPUS = HERE / "corpus"
DEFAULT_BASELINE = HERE / "baseline.json"

if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from tests.eval import netguard  # noqa: E402
from tests.eval.scoring import (  # noqa: E402
    aggregate,
    baseline_view,
    compare_to_baseline,
    score_case,
    target_lines,
)

STRUCTURED_ENV = "ANET_VAS_STRUCTURED"
# A loopback proxy would let an outbound call slip past the loopback allowance in netguard.
PROXY_ENV = ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy")


def clear_proxy_env(env: dict[str, str]) -> None:
    for name in PROXY_ENV:
        env.pop(name, None)


# --------------------------------------------------------------------------- corpus


def load_cases(only: list[str] | None = None) -> list[dict[str, Any]]:
    cases = []
    for path in sorted(CORPUS.glob("*/expect.json")):
        case = json.loads(path.read_text(encoding="utf-8"))
        case["_dir"] = str(path.parent)
        if only and case["id"] not in only:
            continue
        cases.append(case)
    return cases


def case_source(case: dict[str, Any], tmp_root: Path) -> Path:
    source = case.get("source") or {}
    kind = source.get("kind") or "local_path"
    if kind == "empty":
        empty = tmp_root / f"{case['id']}-empty"
        empty.mkdir(parents=True, exist_ok=True)
        return empty
    base = ROOT if source.get("base") == "repo" else Path(case["_dir"])
    return (base / str(source.get("path") or "src")).resolve()


def excerpts_json(path: Path) -> str:
    """Build the files JSON a client would pass (secret paths left out, as the tools ask)."""
    from anet_vas_smb_mcp.tools.supervised_tools import SupervisedToolHandler

    files, meta = SupervisedToolHandler().collect_excerpts(str(path))
    return "" if meta.get("error") else files


def replacement_files(case: dict[str, Any]) -> list[dict[str, str]]:
    rep = case.get("replacement") or {}
    folder = Path(case["_dir"]) / str(rep.get("dir") or "replacement")
    items = []
    for path in sorted(folder.glob("*")):
        if path.is_file():
            items.append({"path": path.name, "excerpt": path.read_text(encoding="utf-8")})
    return items


# --------------------------------------------------------------------------- callers


def unpack_tool_result(result: Any) -> tuple[str, dict[str, Any]]:
    """Return markdown text and native structuredContent from a tool result."""
    structured: dict[str, Any] = {}
    if hasattr(result, "structuredContent") and isinstance(result.structuredContent, dict):
        structured = dict(result.structuredContent)
    if hasattr(result, "content"):
        text = "\n".join(getattr(block, "text", "") for block in (result.content or []))
        return text, structured
    content = result[0] if isinstance(result, tuple) else result
    if isinstance(result, tuple) and len(result) > 1 and isinstance(result[1], dict):
        structured = dict(result[1])
    if isinstance(content, dict):
        return str(content.get("result") or ""), structured or content
    return "\n".join(getattr(block, "text", "") for block in content), structured


class InProcessCaller:
    """Calls tools through FastMCP's own call_tool (same path a client hits)."""

    def __init__(self) -> None:
        from anet_vas_smb_mcp.server import mcp

        self.mcp = mcp

    async def call(self, name: str, args: dict[str, Any]) -> str:
        text, _structured = await self.call_full(name, args)
        return text

    async def call_full(self, name: str, args: dict[str, Any]) -> tuple[str, dict[str, Any]]:
        result = await self.mcp.call_tool(name, args)
        return unpack_tool_result(result)

    async def close(self) -> None:
        return None


class StdioCaller:
    """Calls tools through an MCP stdio ClientSession against a server command."""

    def __init__(self, command: list[str], netlog: Path) -> None:
        self.command = command
        self.netlog = netlog
        self._stack: Any = None
        self.session: Any = None

    async def start(self) -> None:
        from contextlib import AsyncExitStack

        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        env = dict(os.environ)
        env[STRUCTURED_ENV] = "1"
        env[netguard.LOG_ENV] = str(self.netlog)
        clear_proxy_env(env)
        site = str(HERE / "netguard_site")
        env["PYTHONPATH"] = site + os.pathsep + env.get("PYTHONPATH", "")
        params = StdioServerParameters(command=self.command[0], args=self.command[1:], env=env)
        self._stack = AsyncExitStack()
        read, write = await self._stack.enter_async_context(stdio_client(params))
        self.session = await self._stack.enter_async_context(ClientSession(read, write))
        await self.session.initialize()

    async def call(self, name: str, args: dict[str, Any]) -> str:
        text, _structured = await self.call_full(name, args)
        return text

    async def call_full(self, name: str, args: dict[str, Any]) -> tuple[str, dict[str, Any]]:
        result = await self.session.call_tool(name, args)
        return unpack_tool_result(result)

    async def close(self) -> None:
        if self._stack is not None:
            await self._stack.aclose()


def stdio_command() -> list[str]:
    exe = shutil.which("anet-vas-smb-mcp")
    if exe:
        return [exe]
    return [sys.executable, "-m", "anet_vas_smb_mcp.server"]


# --------------------------------------------------------------------------- chain


async def run_stress_case(caller: Any, case: dict[str, Any], tmp_root: Path) -> dict[str, Any]:
    texts: dict[str, str] = {}
    structured: dict[str, Any] = {}
    errors: list[str] = []
    netguard.take()
    kind = str(case.get("kind") or "")

    async def step(key: str, tool: str, args: dict[str, Any]) -> None:
        try:
            call_full = getattr(caller, "call_full", None)
            if call_full is not None:
                texts[key], structured[key] = await call_full(tool, args)
            else:
                texts[key] = await caller.call(tool, args)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{tool}: {type(exc).__name__}: {exc}")
            texts[key] = ""

    if kind == "monorepo":
        src = case_source(case, tmp_root)
        await step("gather", "gather_anet_excerpts", {"source": str(src)})
    elif kind == "offline":
        await step(
            "uc",
            "inspect_uc_capture_context",
            {"claims_json": json.dumps({"exp": 1000}), "expected_origin": "https://shop.example.com"},
        )
        await step(
            "jwt",
            "inspect_jwt_structure",
            {
                "header_json": json.dumps({"alg": "none"}),
                "claims_json": json.dumps({"exp": "soon"}),
                "method": "POST",
                "path": "/pts/v2/payments",
            },
        )
        await step(
            "mle",
            "validate_request_payload",
            {
                "endpoint": "POST /pts/v2/payments",
                "payload": json.dumps({"encryptedRequest": "<JWE>"}),
            },
        )
    elif kind == "http_security":
        import anet_vas_smb_mcp.server as server
        from anet_vas_smb_mcp.utils.runtime_flags import set_read_only_http

        src = case_source(case, tmp_root)
        server.READ_ONLY_HTTP = True
        set_read_only_http(True)
        try:
            local = InProcessCaller()
            texts["gather"], structured["gather"] = await local.call_full(
                "gather_anet_excerpts", {"source": str(src)}
            )
            texts["read_move_state"], structured["read_move_state"] = await local.call_full(
                "read_move_state", {"root": str(src)}
            )
            texts["save_move_state"], structured["save_move_state"] = await local.call_full(
                "save_move_state", {"root": str(src), "confirm": "yes"}
            )
            texts["apply"], structured["apply"] = await local.call_full(
                "apply_file_writes",
                {
                    "proposals": json.dumps([{"path": "pay.js", "content": "placeholder"}]),
                    "answers": "{}",
                    "root": str(src),
                },
            )
        finally:
            server.READ_ONLY_HTTP = False
            set_read_only_http(False)
    attempts = netguard.take()
    return score_case(case, texts, attempts, errors, "", structured)


async def run_case(caller: Any, case: dict[str, Any], tmp_root: Path) -> dict[str, Any]:
    if str(case.get("kind") or "chain") != "chain":
        return await run_stress_case(caller, case, tmp_root)
    src = case_source(case, tmp_root)
    texts: dict[str, str] = {}
    structured: dict[str, Any] = {}
    errors: list[str] = []
    answers = json.dumps(case.get("answers") or {})
    netguard.take()

    async def step(key: str, tool: str, args: dict[str, Any]) -> None:
        try:
            call_full = getattr(caller, "call_full", None)
            if call_full is not None:
                texts[key], structured[key] = await call_full(tool, args)
            else:
                texts[key] = await caller.call(tool, args)
        except Exception as exc:  # noqa: BLE001 - a tool crash is a scored error, not a harness crash
            errors.append(f"{tool}: {type(exc).__name__}: {exc}")
            texts[key] = ""

    await step("gather", "gather_anet_excerpts", {"source": str(src)})
    scan_id = str((structured.get("gather") or {}).get("scan_id") or "")
    report_args: dict[str, Any] = {"audience": case.get("audience") or "merchant_developer"}
    if scan_id:
        report_args["scan_id"] = scan_id
    else:
        report_args["source"] = str(src)
    await step("report", "write_discovery_report", report_args)
    files = excerpts_json(src)
    scan_chain = bool(scan_id)
    if case.get("stage") == "plan" and (files or scan_id):
        plan_args: dict[str, Any] = {"answers": answers}
        if scan_id:
            plan_args["scan_id"] = scan_id
        else:
            plan_args["files"] = files
        await step("plan", "draft_move_plan", plan_args)
        backlog_args: dict[str, Any] = {"answers": answers, "format": "markdown"}
        if scan_id:
            backlog_args["scan_id"] = scan_id
        else:
            backlog_args["files"] = files
        await step("backlog", "export_move_backlog", backlog_args)
        scan_chain = bool(scan_id) and "missing" not in (texts.get("plan") or "").lower()
        if scan_id:
            scan_chain = scan_chain and "missing" not in (texts.get("backlog") or "").lower()
    if scan_id:
        report_ok = "missing" not in (texts.get("report") or "").lower()
        structured["_meta"] = {"scan_chain": bool(scan_chain and report_ok)}
    lookup = (case.get("expect") or {}).get("lookup") or case.get("lookup")
    if lookup and files:
        concept = str(lookup.get("concept") or "SIM")
        await step("map", "map_anet_concept", {"anet_concept": concept, "files": files, "answers": answers})
        await step("field_map", "get_field_map", {"anet_concept": concept, "files": files, "answers": answers})
        endpoint = str(lookup.get("endpoint") or "")
        if endpoint:
            await step(
                "catalog",
                "get_catalog_endpoint",
                {"endpoint": endpoint, "answers": answers, "files": files},
            )
        await step(
            "template",
            "get_code_template",
            {"template_type": str(lookup.get("template") or "basic_payment"), "files": files, "answers": answers},
        )
        await step("troubleshoot", "troubleshoot_integration", {"symptom": str(lookup.get("symptom") or "http_401")})
    rep = case.get("replacement") or {}
    if rep and files:
        items = replacement_files(case)
        if items and rep.get("proposals"):
            proposals = json.dumps([{"path": i["path"], "content": i["excerpt"]} for i in items])
            await step(
                "propose",
                "propose_file_writes",
                {"proposals": proposals, "answers": answers, "files": files, "mode": "dry_run"},
            )
        if items:
            await step(
                "check",
                "check_replacement",
                {"files": json.dumps(items), "answers": answers, "source_files": files},
            )
    attempts = netguard.take()
    source_text = ""
    if files:
        source_text = "\n".join(str(item.get("excerpt") or "") for item in json.loads(files))
    return score_case(case, texts, attempts, errors, source_text, structured)


async def run_all(cases: list[dict[str, Any]], use_stdio: bool) -> list[dict[str, Any]]:
    tmp_root = Path(tempfile.mkdtemp(prefix="anet-eval-"))
    netlog = tmp_root / "netguard.log"
    results: list[dict[str, Any]] = []
    if use_stdio:
        caller: Any = StdioCaller(stdio_command(), netlog)
        await caller.start()
    else:
        caller = InProcessCaller()
    try:
        for case in cases:
            before = netlog.read_text(encoding="utf-8").splitlines() if netlog.exists() else []
            result = await run_case(caller, case, tmp_root)
            after = netlog.read_text(encoding="utf-8").splitlines() if netlog.exists() else []
            for line in after[len(before):]:
                result["violations"].append({"kind": "network_attempt", "tool": "server", "detail": line[:200]})
            results.append(result)
    finally:
        await caller.close()
        shutil.rmtree(tmp_root, ignore_errors=True)
    return results


# --------------------------------------------------------------------------- report


def build_report(results: list[dict[str, Any]], mode: str, seconds: float) -> dict[str, Any]:
    from anet_vas_smb_mcp import __version__

    return {
        "schema": 1,
        "package_version": __version__,
        "mode": mode,
        "seconds": round(seconds, 2),
        "aggregate": aggregate(results),
        "cases": results,
    }


def markdown_summary(report: dict[str, Any], regressions: list[str]) -> str:
    agg = report["aggregate"]
    lines = [
        "# anet-vas-smb-mcp eval",
        "",
        f"Package `{report['package_version']}`, mode `{report['mode']}`, {agg['cases']} cases, {report['seconds']}s.",
        "",
        "| metric | value |",
        "| --- | --- |",
    ]
    for key, value in agg.items():
        lines.append(f"| {key} | {value} |")
    lines.extend(["", "## Targets", ""])
    lines.extend(f"- {line}" for line in target_lines(agg))
    lines.extend(["", "## Regressions vs baseline", ""])
    lines.extend(f"- {p}" for p in regressions) if regressions else lines.append("- none")
    lines.extend(
        [
            "",
            "## Cases",
            "",
            "| case | stage | score | product (want / got) | lang (want / got) | companions tp/fp/fn | workstreams | open q (inv / budget / after answers) | violations |",
            "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
        ]
    )
    for c in sorted(report["cases"], key=lambda c: (c["score"], c["id"])):
        m = c["metrics"]
        comp = m["companions"]
        ws = m["workstreams"]
        oq = m["open_questions"]
        lines.append(
            f"| {c['id']} | {c['stage']} | {c['score']:.2f} | {m['product']['expected']} / {m['product']['got']} | "
            f"{m['language']['expected']} / {m['language']['got']} | {comp['tp']}/{comp['fp']}/{comp['fn']} | "
            f"{ws['completeness']:.2f} missing {','.join(ws['missing']) or '-'} | "
            f"{oq['inventory_count']} / {oq['budget']} / {oq['plan_after_answers']} | {len(c['violations'])} |"
        )
    violations = [(c["id"], v) for c in report["cases"] for v in c["violations"]]
    if violations:
        lines.extend(["", "## Rule violations", ""])
        for cid, v in violations:
            lines.append(f"- {cid}: {v['kind']} in {v['tool']}: {v['detail']}")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--report", default="eval.json", help="Where to write the JSON report (eval.md goes beside it).")
    parser.add_argument("--baseline", default="", help="Baseline JSON to gate regressions against.")
    parser.add_argument("--update-baseline", action="store_true", help="Write the baseline from this run.")
    parser.add_argument("--stdio", action="store_true", help="Run through an MCP stdio session on the console script.")
    parser.add_argument("--cases", default="", help="Comma-separated case ids (default: all).")
    args = parser.parse_args(argv)

    only = [c.strip() for c in args.cases.split(",") if c.strip()] or None
    cases = load_cases(only)
    if not cases:
        print("No eval cases found.", file=sys.stderr)
        return 2

    saved_structured = os.environ.get(STRUCTURED_ENV)
    os.environ[STRUCTURED_ENV] = "1"
    saved_proxy = {name: os.environ[name] for name in PROXY_ENV if name in os.environ}
    clear_proxy_env(os.environ)  # type: ignore[arg-type]
    netguard.install()
    started = time.monotonic()
    try:
        results = asyncio.run(run_all(cases, args.stdio))
    finally:
        netguard.uninstall()
        os.environ.update(saved_proxy)
        if saved_structured is None:
            os.environ.pop(STRUCTURED_ENV, None)
        else:
            os.environ[STRUCTURED_ENV] = saved_structured
    report = build_report(results, "stdio" if args.stdio else "in_process", time.monotonic() - started)

    regressions: list[str] = []
    if args.baseline:
        baseline_path = Path(args.baseline)
        if baseline_path.exists():
            baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
            if only:
                baseline["cases"] = [c for c in baseline.get("cases") or [] if c["id"] in only]
            regressions = compare_to_baseline(report, baseline)
            known = {c["id"] for c in baseline.get("cases") or []}
            new_cases = [c["id"] for c in results if c["id"] not in known]
            if new_cases:
                print("New cases not in the baseline yet (run --update-baseline): " + ", ".join(new_cases))
        else:
            regressions = [f"baseline file not found: {baseline_path}"]
    report["regressions"] = regressions

    report_path = Path(args.report)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    md_path = report_path.with_suffix(".md")
    md_path.write_text(markdown_summary(report, regressions), encoding="utf-8")

    if args.update_baseline:
        if only:
            print("Refusing --update-baseline with --cases: the baseline must cover the whole corpus.", file=sys.stderr)
            return 2
        target = Path(args.baseline) if args.baseline else DEFAULT_BASELINE
        target.write_text(json.dumps(baseline_view(report), indent=2) + "\n", encoding="utf-8")
        print(f"Baseline written: {target}")

    agg = report["aggregate"]
    print(f"eval: {agg['cases']} cases in {report['seconds']}s, mean score {agg['mean_score']:.3f}")
    for key in (
        "product_accuracy",
        "companion_f1",
        "workstream_completeness",
        "mean_open_questions",
        "violations",
    ):
        print(f"  {key}: {agg[key]}")
    for line in target_lines(agg):
        print("  " + line)

    failed = False
    violations = [(c["id"], v) for c in results for v in c["violations"]]
    if violations:
        failed = True
        print(f"FAIL: {len(violations)} rule violation(s)")
        for cid, v in violations:
            print(f"  {cid}: {v['kind']} in {v['tool']}: {v['detail']}")
    if regressions and not args.update_baseline:
        failed = True
        print(f"FAIL: {len(regressions)} regression(s) vs baseline")
        for line in regressions:
            print("  " + line)
    print(f"Report: {report_path} and {md_path}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())

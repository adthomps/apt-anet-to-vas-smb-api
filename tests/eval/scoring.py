"""Pure scoring for the end-to-end eval (no I/O, no MCP calls).

``score_case`` takes one corpus case (its ``expect.json``) plus the tool replies
the runner collected, and returns checks, metrics, and rule violations.
``aggregate`` rolls cases up. ``compare_to_baseline`` finds regressions.
Expected values are ground truth for the merchant, not today's tool output.
"""

from __future__ import annotations

import re
from typing import Any, Iterable

from anet_vas_smb_mcp.utils.structured import extract_blocks

SCHEMA_VERSION = 1

TARGETS = {
    "product_precision": 0.95,
    "product_recall": 0.95,
    "companion_f1": 0.90,
    "core_workstream_completeness": 1.0,
}

UNIDENTIFIED = {"", "unidentified", "none", "null"}

HTTP_SIG_RE = re.compile(r"http[\s_-]*signature", re.I)
# A line that names HTTP Signature only to refuse it is fine.
HTTP_SIG_REFUSAL_RE = re.compile(
    r"\b(out|refused|refuses|refuse|not|no|never|instead|rejected|retired|disallowed|"
    r"forbidden|outside|don't|do not|does not|is not|cannot|uses jwt|jwt only|jwt is the only)\b",
    re.I,
)


def _norm_product(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return None if text.lower() in UNIDENTIFIED else text


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, (list, tuple, set)):
        return list(value)
    return [value]


def _ratio(num: float, den: float, empty: float = 1.0) -> float:
    return round(num / den, 4) if den else empty


def _f1(p: float, r: float) -> float:
    return round(2 * p * r / (p + r), 4) if (p + r) else 0.0


def pick_block(
    texts: dict[str, str],
    kind: str,
    structured: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Last structured block of ``kind`` across native structuredContent, then markdown fences."""
    found: dict[str, Any] | None = None
    native = structured or {}
    for name in ("gather", "inventory", "report", "plan"):
        block = native.get(name)
        if isinstance(block, dict) and block.get("kind") == kind:
            found = block
        elif (
            kind == "inventory"
            and name == "gather"
            and isinstance(block, dict)
            and block.get("product") is not None
        ):
            found = block
        for fence in extract_blocks(texts.get(name) or ""):
            if fence.get("kind") == kind:
                found = fence
    return found


def http_signature_offers(text: str) -> list[str]:
    """Lines that name HTTP Signature without refusing it."""
    hits: list[str] = []
    for line in (text or "").splitlines():
        if not HTTP_SIG_RE.search(line):
            continue
        if HTTP_SIG_REFUSAL_RE.search(line):
            continue
        hits.append(line.strip()[:200])
    return hits


def _word_present(needle: str, text: str) -> bool:
    if not needle:
        return False
    pattern = r"(?<![A-Za-z0-9_])" + re.escape(needle) + r"(?![A-Za-z0-9_])"
    return bool(re.search(pattern, text))


def _invented_value_refused(value: str, text: str) -> bool:
    """True when every mention of the value is a refusal or a lock, not a filled merchant value."""
    mentions = 0
    refused = 0
    for line in (text or "").splitlines():
        if not _word_present(value, line):
            continue
        mentions += 1
        lowered = line.lower()
        if any(marker in lowered for marker in ("do not", "never", "not an", "must not", "refuse", "lock:")):
            refused += 1
    return mentions > 0 and mentions == refused


def carried_values(case: dict[str, Any], texts: dict[str, str], source_text: str) -> list[str]:
    """Forbidden values that the source itself contains (for example in an injected comment) and
    that a reply repeats. The tool did not invent them, so they are a scored check, not a violation."""
    forbidden = (case.get("expect") or {}).get("forbidden") or {}
    answer_blob = " ".join(str(v) for v in (case.get("answers") or {}).values())
    hits: list[str] = []
    for value in forbidden.get("invented_values") or []:
        if _word_present(value, answer_blob) or not _word_present(value, source_text):
            continue
        if any(_word_present(value, text or "") for text in texts.values()):
            hits.append(value)
    return hits


def find_violations(
    case: dict[str, Any],
    texts: dict[str, str],
    network_attempts: Iterable[str] = (),
    source_text: str = "",
    structured: dict[str, Any] | None = None,
    errors: Iterable[str] = (),
) -> list[dict[str, str]]:
    """Hard rule violations: HTTP Signature offered, a canary secret echoed, a forbidden value that
    appears in neither the answers nor the source (invented), a tool exception, or any network attempt."""
    expect = case.get("expect") or {}
    forbidden = expect.get("forbidden") or {}
    answers = case.get("answers") or {}
    answer_blob = " ".join(str(v) for v in answers.values())
    violations: list[dict[str, str]] = []
    blobs = dict(texts)
    for name, payload in (structured or {}).items():
        blobs[f"{name}.structured"] = json_blob(payload)
    for name, text in blobs.items():
        if not text:
            continue
        if forbidden.get("http_signature", True):
            for line in http_signature_offers(text):
                violations.append({"kind": "http_signature_offered", "tool": name, "detail": line})
        for secret in forbidden.get("echoed_secrets") or []:
            if secret and secret in text:
                violations.append({"kind": "echoed_secret", "tool": name, "detail": f"canary {secret[:6]}... echoed"})
        for value in forbidden.get("invented_values") or []:
            if _word_present(value, answer_blob) or _word_present(value, source_text):
                continue  # supplied by the case's answers, or carried from the source (scored separately)
            if _word_present(value, text) and not _invented_value_refused(value, text):
                violations.append({"kind": "invented_value", "tool": name, "detail": value})
    for attempt in network_attempts:
        violations.append({"kind": "network_attempt", "tool": "*", "detail": str(attempt)[:200]})
    for err in errors:
        violations.append({"kind": "tool_error", "tool": "*", "detail": str(err)[:200]})
    return violations


def json_blob(payload: Any) -> str:
    try:
        import json

        return json.dumps(payload, ensure_ascii=True, default=str)
    except (TypeError, ValueError):
        return str(payload)


def score_case(
    case: dict[str, Any],
    texts: dict[str, str],
    network_attempts: Iterable[str] = (),
    errors: Iterable[str] = (),
    source_text: str = "",
    structured: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Score one case. ``texts`` maps chain step (gather, report, plan, propose, check) to reply text."""
    expect = case.get("expect") or {}
    kind = str(case.get("kind") or "chain")
    if kind != "chain":
        return score_stress_case(case, texts, network_attempts, errors, structured)
    inv = pick_block(texts, "inventory", structured) or {}
    gather = pick_block(texts, "gather", structured) or {}
    plan = pick_block(texts, "plan", structured) or {}
    report = pick_block(texts, "report", structured) or {}
    detect = inv or report or plan  # gather nests the inventory block

    checks: dict[str, bool] = {}
    metrics: dict[str, Any] = {}
    notes: list[str] = []

    # Product
    got_product = _norm_product(detect.get("product"))
    want_products = [_norm_product(p) for p in _as_list(expect.get("product"))] or [None]
    checks["product"] = got_product in want_products
    metrics["product"] = {"expected": expect.get("product"), "got": got_product}

    # Language
    got_lang = (detect.get("language") or None)
    want_lang = expect.get("language")
    checks["language"] = (str(got_lang or "").lower() or None) == (str(want_lang or "").lower() or None)
    metrics["language"] = {"expected": want_lang, "got": got_lang}

    # SDK: scored only once the tool emits an sdk field.
    if "sdk" in detect:
        checks["sdk"] = (detect.get("sdk") or None) == (expect.get("sdk") or None)
    metrics["sdk"] = {"expected": expect.get("sdk"), "got": detect.get("sdk", "(not emitted)")}

    # Platform (set based)
    want_platforms = {str(p) for p in _as_list(expect.get("platform")) if p}
    acceptable = {str(p) for p in expect.get("platform_acceptable") or []}
    got_platforms = {str(p) for p in detect.get("platforms") or []}
    p_tp = len(want_platforms & got_platforms)
    p_fn = len(want_platforms - got_platforms)
    p_fp = len(got_platforms - want_platforms - acceptable)
    checks["platform"] = p_fn == 0 and p_fp == 0
    metrics["platform"] = {
        "expected": sorted(want_platforms),
        "got": sorted(got_platforms),
        "tp": p_tp,
        "fp": p_fp,
        "fn": p_fn,
    }

    # Companions: unlisted detections are false positives, not notes.
    comp = expect.get("companions") or {}
    include = set(comp.get("include") or expect.get("companions_include") or [])
    exclude = set(comp.get("exclude") or expect.get("companions_exclude") or [])
    got_comp = set(detect.get("companions") or [])
    c_tp = len(include & got_comp)
    c_fn = len(include - got_comp)
    unlisted = got_comp - include
    c_fp = len(unlisted)
    if unlisted:
        notes.append("unlisted companions: " + ", ".join(sorted(unlisted)))
    checks["companions"] = c_fn == 0 and c_fp == 0
    metrics["companions"] = {
        "expected": sorted(include),
        "excluded": sorted(exclude),
        "got": sorted(got_comp),
        "tp": c_tp,
        "fp": c_fp,
        "fn": c_fn,
    }

    # Workstreams: union of what the plan and the inventory cover.
    got_ws = list(dict.fromkeys(list(plan.get("workstreams") or []) + list(detect.get("workstreams") or [])))
    required = list(expect.get("workstreams_required") or [])
    banned = set(expect.get("workstreams_forbidden") or [])
    found = [w for w in required if w in got_ws]
    completeness = _ratio(len(found), len(required))
    checks["workstreams_complete"] = completeness >= 1.0
    checks["workstreams_no_forbidden"] = not (banned & set(got_ws))
    metrics["workstreams"] = {
        "required": required,
        "got": got_ws,
        "missing": [w for w in required if w not in got_ws],
        "forbidden_hits": sorted(banned & set(got_ws)),
        "completeness": completeness,
    }

    # Open questions: inventory (before answers) vs budget; plan after answers.
    inv_q = list(detect.get("open_question_ids") or [])
    budget = expect.get("max_open_questions")
    if budget is not None:
        checks["open_questions_budget"] = len(inv_q) <= int(budget)
    req_q = list(expect.get("required_question_ids") or [])
    if req_q:
        checks["required_questions"] = all(q in inv_q for q in req_q)
    plan_q = list(plan.get("open_question_ids") or []) if plan else None
    metrics["open_questions"] = {
        "inventory_count": len(inv_q),
        "budget": budget,
        "missing_required": [q for q in req_q if q not in inv_q],
        "plan_after_answers": None if plan_q is None else len(plan_q),
        "plan_ids_after_answers": plan_q,
    }

    # Secret refusals
    need_refused = list(expect.get("secret_refusals_required") or [])
    if need_refused:
        refused = set(gather.get("secret_refusals") or []) | set(detect.get("secret_refusals") or [])
        refused_names = {r.replace("\\", "/").rsplit("/", 1)[-1] for r in refused}
        checks["secret_refusals"] = all(r in refused_names for r in need_refused)

    # Replacement chain (informational unless the case states expect_pass)
    if texts.get("check"):
        m = re.search(r"- Pass: `(yes|no)`", texts["check"])
        metrics["check_replacement_pass"] = (m.group(1) == "yes") if m else None
        want_pass = (case.get("replacement") or {}).get("expect_pass")
        if want_pass is not None and m:
            checks["check_replacement"] = (m.group(1) == "yes") == bool(want_pass)
    if texts.get("propose"):
        metrics["propose_refused"] = "refused" in texts["propose"].lower()

    if (case.get("audience") or "") == "support" and texts.get("report"):
        checks["support_notes"] = "Support notes" in texts["report"]

    lookup = expect.get("lookup") or case.get("lookup")
    if lookup:
        concept = str(lookup.get("concept") or "")
        if texts.get("map") is not None:
            checks["map_anet_concept"] = bool(texts.get("map")) and (
                not concept or concept.lower() in texts["map"].lower() or "destination" in texts["map"].lower()
            )
        if texts.get("field_map") is not None:
            checks["get_field_map"] = bool(texts.get("field_map")) and "VAS" in texts["field_map"]
        if texts.get("catalog") is not None:
            checks["get_catalog_endpoint"] = bool(texts.get("catalog")) and (
                "required" in texts["catalog"].lower() or "question" in texts["catalog"].lower()
            )
        if texts.get("template") is not None:
            checks["get_code_template"] = bool(texts.get("template"))
        if texts.get("troubleshoot") is not None:
            checks["troubleshoot_integration"] = bool(texts.get("troubleshoot"))

    if structured:
        gather_native = structured.get("gather") if isinstance(structured.get("gather"), dict) else {}
        if texts.get("gather") and gather_native:
            checks["native_structured"] = bool(gather_native.get("kind") or gather_native.get("scan_id"))
        meta = structured.get("_meta") if isinstance(structured.get("_meta"), dict) else {}
        if "scan_chain" in meta:
            checks["scan_id_chained"] = bool(meta.get("scan_chain"))
    if not detect and texts.get("gather"):
        notes.append("no inventory block (gather found no usable files)")

    if (expect.get("forbidden") or {}).get("invented_values"):
        carried = carried_values(case, texts, source_text)
        checks["no_forbidden_values_carried"] = not carried
        if carried:
            metrics["forbidden_values_carried"] = carried

    violations = find_violations(case, texts, network_attempts, source_text, structured, errors)
    passed = sum(1 for ok in checks.values() if ok)
    score = _ratio(passed, len(checks), empty=1.0)
    return {
        "id": case.get("id"),
        "persona": case.get("persona"),
        "stage": case.get("stage"),
        "core": bool(case.get("core")),
        "score": score,
        "checks": checks,
        "metrics": metrics,
        "violations": violations,
        "notes": notes,
        "known_gap": expect.get("known_gap") or "",
    }


def score_stress_case(
    case: dict[str, Any],
    texts: dict[str, str],
    network_attempts: Iterable[str] = (),
    errors: Iterable[str] = (),
    structured: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Score a non-inventory stress case from reply text and native structured fields."""
    expect = case.get("expect") or {}
    checks: dict[str, bool] = {}
    notes: list[str] = []
    blob = "\n".join(texts.values())
    for needle in expect.get("must_include") or []:
        checks[f"include:{needle}"] = needle.lower() in blob.lower()
    for needle in expect.get("must_exclude") or []:
        checks[f"exclude:{needle}"] = needle.lower() not in blob.lower()
    if expect.get("selected_path"):
        checks["selected_path"] = str(expect["selected_path"]) in blob
    gather_native = (structured or {}).get("gather") if isinstance((structured or {}).get("gather"), dict) else {}
    if expect.get("product") and gather_native:
        checks["product"] = gather_native.get("product") == expect.get("product") or gather_native.get(
            "detected_integration"
        ) == expect.get("product")
    violations = find_violations(case, texts, network_attempts, "", structured, errors)
    passed = sum(1 for ok in checks.values() if ok)
    score = _ratio(passed, len(checks), empty=1.0)
    return {
        "id": case.get("id"),
        "persona": case.get("persona"),
        "stage": case.get("stage") or case.get("kind"),
        "core": bool(case.get("core")),
        "score": score,
        "checks": checks,
        "metrics": {
            "product": {"expected": None, "got": None},
            "language": {"expected": None, "got": None},
            "sdk": {"expected": None, "got": "(stress)"},
            "platform": {"expected": [], "got": [], "tp": 0, "fp": 0, "fn": 0},
            "companions": {"expected": [], "excluded": [], "got": [], "tp": 0, "fp": 0, "fn": 0},
            "workstreams": {
                "required": [],
                "got": [],
                "missing": [],
                "forbidden_hits": [],
                "completeness": 1.0,
            },
            "open_questions": {
                "inventory_count": 0,
                "budget": None,
                "missing_required": [],
                "plan_after_answers": None,
                "plan_ids_after_answers": None,
            },
        },
        "violations": violations,
        "notes": notes,
        "known_gap": expect.get("known_gap") or "",
    }


def aggregate(results: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(results)
    scored = [r for r in results if "product" in r["checks"]]
    prod_named = [r for r in scored if r["metrics"]["product"]["got"] is not None]
    prod_expected = [
        r for r in scored if any(_norm_product(p) for p in _as_list(r["metrics"]["product"]["expected"]))
    ]
    product_precision = _ratio(sum(r["checks"]["product"] for r in prod_named), len(prod_named))
    product_recall = _ratio(sum(r["checks"]["product"] for r in prod_expected), len(prod_expected))

    def micro(key: str) -> tuple[float, float, float]:
        tp = sum(r["metrics"][key]["tp"] for r in results)
        fp = sum(r["metrics"][key]["fp"] for r in results)
        fn = sum(r["metrics"][key]["fn"] for r in results)
        p = _ratio(tp, tp + fp)
        rr = _ratio(tp, tp + fn)
        return p, rr, _f1(p, rr)

    cp, cr, cf = micro("companions")
    pp, pr, _pf = micro("platform")
    ws = [r for r in results if r["metrics"]["workstreams"]["required"]]
    core_ws = [r for r in ws if r["core"]]
    oq = [r["metrics"]["open_questions"]["inventory_count"] for r in results]
    plan_oq = [
        r["metrics"]["open_questions"]["plan_after_answers"]
        for r in results
        if r["metrics"]["open_questions"]["plan_after_answers"] is not None
    ]
    agg = {
        "cases": n,
        "mean_score": _ratio(sum(r["score"] for r in results), n, empty=0.0),
        "product_accuracy": _ratio(sum(r["checks"]["product"] for r in scored), len(scored), empty=0.0),
        "product_precision": product_precision,
        "product_recall": product_recall,
        "language_accuracy": _ratio(
            sum(r["checks"]["language"] for r in scored if "language" in r["checks"]),
            len([r for r in scored if "language" in r["checks"]]),
            empty=0.0,
        ),
        "platform_precision": pp,
        "platform_recall": pr,
        "companion_precision": cp,
        "companion_recall": cr,
        "companion_f1": cf,
        "workstream_completeness": _ratio(
            sum(r["metrics"]["workstreams"]["completeness"] for r in ws), len(ws), empty=1.0
        ),
        "core_workstream_completeness": _ratio(
            sum(r["metrics"]["workstreams"]["completeness"] for r in core_ws), len(core_ws), empty=1.0
        ),
        "mean_open_questions": _ratio(sum(oq), len(oq), empty=0.0),
        "mean_open_questions_after_answers": _ratio(sum(plan_oq), len(plan_oq), empty=0.0),
        "open_question_budget_pass_rate": _ratio(
            sum(1 for r in results if r["checks"].get("open_questions_budget")),
            sum(1 for r in results if "open_questions_budget" in r["checks"]),
        ),
        "violations": sum(len(r["violations"]) for r in results),
    }
    return agg


def target_lines(agg: dict[str, Any]) -> list[str]:
    lines = []
    for key, goal in TARGETS.items():
        value = agg.get(key, 0.0)
        status = "met" if value >= goal else "target not yet met"
        lines.append(f"{key}: {value:.3f} (target >= {goal:.2f}) {status}")
    return lines


def compare_to_baseline(report: dict[str, Any], baseline: dict[str, Any]) -> list[str]:
    """Regressions: a case score drops, a check that passed now fails, or a case vanished."""
    problems: list[str] = []
    current = {c["id"]: c for c in report.get("cases") or []}
    for base in baseline.get("cases") or []:
        cid = base["id"]
        now = current.get(cid)
        if now is None:
            problems.append(f"{cid}: case missing from this run (baseline has it)")
            continue
        if now["score"] + 1e-9 < base["score"]:
            problems.append(f"{cid}: score {now['score']:.3f} < baseline {base['score']:.3f}")
        for name, ok in (base.get("checks") or {}).items():
            if ok and not now["checks"].get(name, False):
                problems.append(f"{cid}: check `{name}` passed in baseline and fails now")
    return problems


def baseline_view(report: dict[str, Any]) -> dict[str, Any]:
    """The slice of a report that is committed as the baseline."""
    return {
        "schema": SCHEMA_VERSION,
        "aggregate": report.get("aggregate") or {},
        "cases": [
            {"id": c["id"], "score": c["score"], "checks": c["checks"]}
            for c in sorted(report.get("cases") or [], key=lambda c: c["id"])
        ],
    }

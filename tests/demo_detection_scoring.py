"""Score demo detection cases against expected-result fixtures.

CI-friendly helper used by ``test_demo_detection_harness``. No network, no
payments, no secret contents. Demo material stays outside the catalog.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
EXPECTATIONS_DIR = Path(__file__).resolve().parent / "fixtures" / "demo_expectations"

PRODUCT_RE = re.compile(r"Detected product:\s*`([^`]+)`")
COMPANION_BULLET_RE = re.compile(r"^- `([^`]+)` \([^)]+\): signals ", re.M)


@dataclass
class ScoreIssue:
    kind: str  # miss | false_hit
    detail: str


@dataclass
class CaseScore:
    case_id: str
    ok: bool
    issues: list[ScoreIssue] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def add_miss(self, detail: str) -> None:
        self.issues.append(ScoreIssue("miss", detail))
        self.ok = False

    def add_false_hit(self, detail: str) -> None:
        self.issues.append(ScoreIssue("false_hit", detail))
        self.ok = False


def load_expectation_cases() -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []
    for path in sorted(EXPECTATIONS_DIR.glob("*.json")):
        cases.append(json.loads(path.read_text(encoding="utf-8")))
    return cases


def resolve_local_path(source: dict[str, Any]) -> Path:
    override_env = str(source.get("optional_override_env") or "").strip()
    if override_env:
        override = os.environ.get(override_env, "").strip()
        if override:
            return Path(override).expanduser()
    rel = str(source.get("path") or "").strip()
    if not rel:
        raise ValueError("local_path source requires path")
    return (ROOT / rel).resolve()


def detected_product(text: str) -> str | None:
    match = PRODUCT_RE.search(text)
    return match.group(1) if match else None


def detected_companions(text: str) -> set[str]:
    return set(COMPANION_BULLET_RE.findall(text))


def assert_substrings(score: CaseScore, text: str, needles: list[str] | None, *, kind: str) -> None:
    for needle in needles or []:
        if needle not in text:
            if kind == "must_contain":
                score.add_miss(f"missing substring: {needle!r}")
            else:
                score.add_miss(f"missing {kind}: {needle!r}")


def assert_absent(score: CaseScore, text: str, needles: list[str] | None) -> None:
    for needle in needles or []:
        if needle in text:
            score.add_false_hit(f"unexpected substring: {needle!r}")


def score_inventory_expect(score: CaseScore, text: str, expect: dict[str, Any]) -> None:
    product = expect.get("product")
    if product is not None:
        found = detected_product(text)
        if found != product:
            score.add_miss(f"product expected {product!r}, got {found!r}")

    companions = detected_companions(text)
    for needed in expect.get("companions_include") or []:
        if needed not in companions and f"`{needed}`" not in text:
            score.add_miss(f"companion miss: {needed!r}")
    for banned in expect.get("companions_exclude") or []:
        if banned in companions:
            score.add_false_hit(f"companion false hit: {banned!r}")

    for fragment in expect.get("destination_substrings") or []:
        if fragment not in text:
            score.add_miss(f"destination miss: {fragment!r}")

    assert_substrings(score, text, expect.get("must_contain"), kind="must_contain")
    assert_absent(score, text, expect.get("must_not_contain"))
    assert_absent(score, text, expect.get("false_hit_substrings"))


def make_temp_secrets_tree() -> tempfile.TemporaryDirectory[str]:
    tmp = tempfile.TemporaryDirectory(prefix="anet-demo-secrets-")
    root = Path(tmp.name)
    (root / "pay.js").write_text(
        "createTransactionRequest amount PLACEHOLDER https://apitest.authorize.net/xml/v1/request.api\n",
        encoding="utf-8",
    )
    (root / ".env").write_text("SUPER_SECRET_VALUE=do-not-print\n", encoding="utf-8")
    (root / ".dev.vars").write_text("ANOTHER_SECRET=do-not-print\n", encoding="utf-8")
    (root / "keys.p12").write_bytes(b"P12_BLOB_SHOULD_NOT_APPEAR")
    return tmp

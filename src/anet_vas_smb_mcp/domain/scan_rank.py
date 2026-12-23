"""Score gather candidates so payment files beat alphabetical order.

Pass 1 ranks eligible paths. Pass 2 reads the highest-signal files plus
dependency manifests. Secret paths stay unread. This module does not send
a payment.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Iterable

MANIFEST_NAMES = {
    "package.json",
    "composer.json",
    "requirements.txt",
    "pyproject.toml",
    "pom.xml",
    "gemfile",
    "go.mod",
    "pipfile",
    "packages.config",
    "build.gradle",
    "build.gradle.kts",
}

_PATH_SIGNALS = re.compile(
    r"authorize|authorizenet|anet|acceptjs|accept[-_]?hosted|checkout|"
    r"payment|webhook|silent[-_]?post|relay|cim|arb|transact|opaque|"
    r"fingerprint|unified[-_]?checkout|flex",
    re.I,
)
_CONTENT_SIGNALS = re.compile(
    r"authorize\.net|authorizenet|x_fp_hash|x_login|x_tran_key|"
    r"createTransactionRequest|Accept\.js|opaqueData|Accept\.dispatchData|"
    r"X-ANET-Signature|x_silent_post|getHostedPaymentPageRequest|"
    r"net\\authorize|net\.authorize|APIContracts|transact\.dll|"
    r"api\.authorize\.net|apitest\.authorize\.net",
    re.I,
)
_LOW_VALUE_SUFFIXES = {".css", ".md", ".txt", ".map"}
_LOW_VALUE_DIRS = {"test", "tests", "docs", "doc", "examples", "example", "fixtures", "spec"}


def is_manifest_path(path: str) -> bool:
    name = Path(path).name.lower()
    if name in MANIFEST_NAMES:
        return True
    return Path(path).suffix.lower() == ".csproj"


def path_score(path: str) -> int:
    """Rank a path before any file body is read."""
    posix = path.replace("\\", "/")
    name = Path(posix).name
    score = 0
    if is_manifest_path(posix):
        score += 80
    if _PATH_SIGNALS.search(posix):
        score += 50
    parts = {part.lower() for part in posix.split("/")[:-1]}
    if parts & _LOW_VALUE_DIRS:
        score -= 20
    suffix = Path(name).suffix.lower()
    if suffix in _LOW_VALUE_SUFFIXES and not _PATH_SIGNALS.search(posix):
        score -= 10
    if suffix in {".js", ".ts", ".py", ".php", ".cs", ".java", ".rb", ".go", ".html"}:
        score += 5
    return score


def content_score(text: str) -> int:
    """Add a fast Authorize.Net / checkout / webhook signal match."""
    if not text:
        return 0
    hits = _CONTENT_SIGNALS.findall(text)
    if not hits:
        return 0
    return min(40 + 5 * len(hits), 80)


def candidate_score(path: str, peek: str = "") -> int:
    return path_score(path) + content_score(peek)


def select_ranked_paths(
    candidates: Iterable[dict[str, Any]],
    limit: int,
) -> list[dict[str, Any]]:
    """Keep every candidate when under the cap; otherwise manifests plus top scores."""
    rows = list(candidates)
    if limit < 1:
        return []
    if len(rows) <= limit:
        return sorted(rows, key=lambda row: str(row.get("path") or ""))
    manifests = [row for row in rows if is_manifest_path(str(row.get("path") or ""))]
    others = [row for row in rows if not is_manifest_path(str(row.get("path") or ""))]
    manifests.sort(
        key=lambda row: (
            str(row.get("path") or "").count("/"),
            -int(row.get("score") or 0),
            str(row.get("path") or ""),
        )
    )
    others.sort(
        key=lambda row: (-int(row.get("score") or 0), str(row.get("path") or "")),
    )
    manifest_cap = max(5, limit // 4)
    manifests = manifests[:manifest_cap]
    chosen: list[dict[str, Any]] = []
    seen: set[str] = set()
    for row in manifests + others:
        path = str(row.get("path") or "")
        if path in seen:
            continue
        chosen.append(row)
        seen.add(path)
        if len(chosen) >= limit:
            break
    chosen.sort(key=lambda row: str(row.get("path") or ""))
    return chosen

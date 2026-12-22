"""Path, content, and proposal validation for supervised writes.

Guidance only. This module does not write files or send a payment.
"""

from __future__ import annotations

import difflib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from anet_vas_smb_mcp.domain.scan_limits import MAX_FILE_BYTES, TEXT_SUFFIXES
from anet_vas_smb_mcp.domain.secret_paths import is_secret_path_name
from anet_vas_smb_mcp.utils.redact import (
    find_named_secrets,
    find_pans,
    mask_named_values,
)

CIM_ARB_MIGRATION_NAME_TOKENS = (
    "cim-export",
    "cim_export",
    "cim-migration",
    "cim_migration",
    "arb-export",
    "arb_export",
    "arb-migration",
    "arb_migration",
    "profile-export",
    "profile_export",
    "subscription-export",
    "subscription_export",
)
CIM_ARB_INVENT_CLAIMS = (
    "export all customer profiles",
    "automatically migrate cim",
    "automatically migrate arb",
    "bulk import subscriptions from authorize.net",
    "steps to export cim",
    "steps to export arb",
    "how to export customer profiles from authorize.net",
    "how to move arb subscriptions automatically",
    "invented cim migration",
    "invented arb migration",
)
# Proposed writes must not land where code runs on its own: git internals and hooks, CI.
CODE_EXECUTION_DIRS = (".git", ".husky", ".circleci")
CODE_EXECUTION_PREFIXES = (".github/workflows/", ".github/actions/", ".gitlab/")
CODE_EXECUTION_FILES = {
    ".gitlab-ci.yml",
    "jenkinsfile",
    ".travis.yml",
    "azure-pipelines.yml",
    "bitbucket-pipelines.yml",
    ".pre-commit-config.yaml",
}
WRITE_REFUSED_DIRS = {
    ".vscode",
    ".cursor",
    ".claude",
    ".devcontainer",
    ".agents",
    ".codex",
    ".grok",
    ".idea",
    ".github",
}
WRITE_REFUSED_FILES = {
    ".mcp.json",
    "agents.md",
    "claude.md",
    "package.json",
    "setup.py",
    "conftest.py",
    "makefile",
    ".envrc",
    "pyproject.toml",
    "setup.cfg",
    "composer.json",
    "pom.xml",
    "build.gradle",
    "build.gradle.kts",
    "gemfile",
    "go.mod",
    "pipfile",
    "dockerfile",
    "sitecustomize.py",
    "usercustomize.py",
    ".cursorrules",
    ".windsurfrules",
    "copilot-instructions.md",
    ".bashrc",
    ".profile",
    ".zshrc",
}
WRITE_REFUSED_SUFFIXES = {".csproj", ".vbproj", ".fsproj", ".targets", ".props"}
# Secret names whose literal values must never appear in a proposed file.
PROPOSAL_SECRET_NAME_RE = re.compile(
    r"(?i)(transaction[_-]?key|trans[_-]?key|tran[_-]?key|shared[_-]?secret|secret(?:[_-]?key)?|secretKey|api[_-]?key"
    r"|password|passwd|private[_-]?key|signature[_-]?key|p12[_-]?password|key[_-]?password|VAS_SMB_SECRET_KEY)"
)
HTTP_SIGNATURE_CONTENT_RE = re.compile(
    r"(?i)(httpsignature|http[_-]signature|signature\s*:\s*keyid\s*=|keyid\s*=\s*\"|"
    r"[\"']signature[\"']\]?\s*[:,=]|\bsignature\s+header\b|\bdigest\s*:\s*sha-256=)"
)
HTTP_SIGNATURE_PHRASE_RE = re.compile(r"(?i)\bhttp\s+signature\b")
_NEGATION_RE = re.compile(r"(?i)\b(no|not|never|don't|do not|out of|instead of|without|refuse[ds]?)\b")

SAMPLE_VALUE_TOKENS = (
    ("4111111111111111", "card number"),
    ("10.00", "sample amount"),
    ("21.00", "sample amount"),
    ("http://localhost:8080", "sample origin"),
    ("buyer@example.com", "sample bill-to"),
)


@dataclass
class ProposalValidation:
    """Structured result of proposal parsing and path/content checks."""

    status: str
    message: str = ""
    accepted: list[dict[str, str]] = field(default_factory=list)
    refused: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.status == "ready"



def _parse_proposals(proposals: str) -> list[dict[str, str]] | str:
    raw = proposals.strip()
    if not raw:
        return 'Pass `proposals` as a JSON list of {"path": "...", "content": "..."}.'
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return "Could not parse `proposals` as JSON."
    if isinstance(data, dict):
        data = data.get("proposals") or data.get("files") or data.get("items") or []
    if not isinstance(data, list) or not data:
        return "Pass `proposals` as a non-empty JSON list of path and content."
    parsed: list[dict[str, str]] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        path = str(item.get("path") or "").strip()
        content = str(item.get("content") or item.get("excerpt") or "")
        if not path:
            continue
        parsed.append({"path": path, "content": content})
    if not parsed:
        return "Pass `proposals` as a non-empty JSON list of path and content."
    return parsed


def _proposal_refusal(path: str, content: str, answers: dict[str, Any], facts: dict[str, Any]) -> str:
    if is_secret_path_name(path):
        return "secret path refused"
    if ":" in path:
        return "path must not contain ':'"
    normalized = _normalize_write_path(path)
    if not normalized:
        return "path must be relative to root and stay inside it"
    lowered_path = normalized.lower()
    if lowered_path.startswith("/") or re.match(r"^[a-z]:", lowered_path) or ".." in lowered_path.split("/"):
        return "path must be relative to root and stay inside it"
    exec_reason = _write_path_reason(lowered_path)
    if exec_reason:
        return exec_reason
    if any(token in lowered_path for token in CIM_ARB_MIGRATION_NAME_TOKENS):
        return "CIM/ARB migration files are not invented"
    lowered = content.lower()
    if any(claim in lowered for claim in CIM_ARB_INVENT_CLAIMS):
        return "CIM/ARB transfer steps are not invented (existing data needs the official PCI-compliant data transfer)"
    supplied = "\n".join(
        [str(value) for value in answers.values() if str(value).strip()]
        + [str(facts.get("blob") or "")]
    ).lower()
    for token, label in SAMPLE_VALUE_TOKENS:
        if token.lower() in lowered and token.lower() not in supplied:
            return f"merchant value was not supplied ({label})"
    content_reason = _content_refusal(content)
    if content_reason:
        return content_reason
    return ""


def _normalize_write_path(path: str) -> str:
    """Normalize a proposal path: slash separators, and ``rstrip('. ')`` on each segment."""
    parts: list[str] = []
    for part in str(path or "").replace("\\", "/").split("/"):
        if part in {".", ".."}:
            parts.append(part)
            continue
        cleaned = part.rstrip(". ")
        if not cleaned or cleaned == ".":
            continue
        parts.append(cleaned)
    return "/".join(parts)


def _write_path_reason(rel_path: str) -> str:
    """Reason text when a write path is refused by the allowlist or a blocked name."""
    if ":" in rel_path:
        return "path must not contain ':'"
    normalized = _normalize_write_path(rel_path)
    parts = [part for part in normalized.lower().split("/") if part]
    if not parts:
        return "path must be relative to root and stay inside it"
    if any(part in WRITE_REFUSED_DIRS or part in CODE_EXECUTION_DIRS for part in parts):
        return "writes to editor, agent, git, hook, and CI paths are refused"
    joined = "/".join(parts)
    if any(joined.startswith(prefix) or ("/" + prefix) in ("/" + joined) for prefix in CODE_EXECUTION_PREFIXES):
        return "git internals, hooks, and CI paths run code; writes there are refused"
    if parts[-1] in CODE_EXECUTION_FILES or parts[-1] in WRITE_REFUSED_FILES:
        return "writes to editor, agent, package, and CI files are refused"
    suffix = Path(parts[-1]).suffix.lower()
    if suffix in WRITE_REFUSED_SUFFIXES:
        return "writes to MSBuild project and target files are refused"
    if suffix not in TEXT_SUFFIXES:
        return "writes are limited to source-file extensions"
    return ""


def _code_execution_path_reason(rel_path: str) -> str:
    """Reason text when ``rel_path`` is a git-internal, hook, or CI path, else ''."""
    return _write_path_reason(rel_path)


def _content_refusal(content: str) -> str:
    """Refuse card numbers, secret literals, and HTTP Signature construction in proposals."""
    if find_pans(content):
        return "content holds a card number (Luhn-valid 13-19 digits); card data is never written"
    for name, _value in find_named_secrets(content):
        bare = re.sub(r"^(?:set|get|with)(?=[A-Z_])", "", name)
        if PROPOSAL_SECRET_NAME_RE.search(bare) or PROPOSAL_SECRET_NAME_RE.search(name):
            return (
                f"content holds a literal value for `{name}`; read secrets from the secret store "
                "(for example a VAS_SMB_* environment variable), never a literal"
            )
    if HTTP_SIGNATURE_CONTENT_RE.search(content):
        return "content builds request-signature auth; this guide is JWT only"
    for line in content.splitlines():
        if HTTP_SIGNATURE_PHRASE_RE.search(line) and not _NEGATION_RE.search(line):
            return "content builds request-signature auth; this guide is JWT only"
    if re.search(r"(?i)v-c-merchant-id", content) and re.search(r"(?i)\bsignature\b", content) and re.search(
        r"(?i)\bdigest\b", content
    ):
        return "content builds request-signature auth (v-c-merchant-id + Digest + Signature); this guide is JWT only"
    return ""


def _path_has_symlink(root_path: Path, target: Path) -> bool:
    """True when the write target or a parent under root is a symlink."""
    cursor = target
    try:
        root_resolved = root_path.resolve()
    except (OSError, RuntimeError):
        return True
    while True:
        try:
            if cursor.is_symlink():
                return True
        except OSError:
            return True
        if cursor == root_path or cursor == root_resolved:
            return False
        parent = cursor.parent
        if parent == cursor:
            return False
        cursor = parent


def _target_in_root(root_path: Path | None, rel: str) -> Path | None:
    """Resolve ``rel`` under ``root_path``; None when it escapes the root (links included)."""
    if root_path is None:
        return None
    normalized = _normalize_write_path(rel)
    if not normalized or ":" in rel:
        return None
    target = (root_path / normalized).resolve()
    try:
        target.relative_to(root_path)
    except ValueError:
        return None
    return target


def _unified_diff(target: Path, rel: str, new_content: str) -> str:
    try:
        with target.open("rb") as handle:
            data = handle.read(MAX_FILE_BYTES + 1)
    except OSError:
        return "(existing file could not be read)"
    if b"\0" in data[:4096]:
        return "(existing file is binary; no diff shown)"
    current = data[:MAX_FILE_BYTES].decode("utf-8", errors="replace")
    current, _changed = mask_named_values(current)
    diff = difflib.unified_diff(
        current.splitlines(keepends=True),
        new_content.splitlines(keepends=True),
        fromfile=f"a/{rel}",
        tofile=f"b/{rel}",
    )
    text = "".join(line if line.endswith("\n") else line + "\n" for line in diff).rstrip("\n")
    return text or "(no changes)"


def preview_write_status(preview: str) -> str:
    """Classify a propose_file_writes reply. Prefer ProposalValidation when available."""
    text = preview or ""
    if text.startswith("Could not parse") or text.startswith("Pass `proposals`") or text.startswith("Pass `answers`"):
        return "parse_error"
    if text.startswith("# Propose writes refused") or "Accepted proposals: 0" in text:
        return "none_accepted"
    return "ready"


def validate_proposals(
    proposals: str,
    answers: dict[str, Any],
    facts: dict[str, Any],
) -> ProposalValidation:
    parsed = _parse_proposals(proposals)
    if isinstance(parsed, str):
        return ProposalValidation(status="parse_error", message=parsed)
    accepted: list[dict[str, str]] = []
    refused: list[str] = []
    for item in parsed:
        reason = _proposal_refusal(item["path"], item["content"], answers, facts)
        if reason:
            refused.append(f"`{item['path']}`: {reason}")
            continue
        accepted.append(item)
    if not accepted:
        return ProposalValidation(status="none_accepted", accepted=accepted, refused=refused)
    return ProposalValidation(status="ready", accepted=accepted, refused=refused)


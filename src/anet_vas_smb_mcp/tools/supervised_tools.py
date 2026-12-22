"""Supervised migration surfaces: gather, propose writes, compile/test commands.

These tools stay human-gated. They do not send a payment, do not invent merchant
values, and do not invent CIM/ARB migration steps. Default write mode is dry-run.
"""

from __future__ import annotations

import difflib
import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

from anet_vas_smb_mcp.services.jwt_auth import (
    jwt_form_unanswered_reply,
    normalize_jwt_form,
    official_sdk_resources,
)
from anet_vas_smb_mcp.tools.inventory_tools import (
    EXCERPT_LIMIT,
    YES_ANSWERS,
    InventoryToolHandler,
    _collect_facts,
    _detect_companions,
    _detect_product,
    _open_questions,
    _parse_answers,
    _parse_files,
    http_signature_refusal,
    is_http_signature,
    is_secret_path_name,
    language_unanswered_reply,
    resolve_coding_language,
)
from anet_vas_smb_mcp.utils.constants import ApiHosts, EnvNames, PortalUrls
from anet_vas_smb_mcp.utils.redact import (
    find_named_secrets,
    find_pans,
    mask_named_values,
    mask_text,
)
from anet_vas_smb_mcp.utils.structured import maybe_append
from anet_vas_smb_mcp.utils.target import path_within_any_root
from anet_vas_smb_mcp.utils.untrusted import (
    UNTRUSTED_SCAN_BANNER,
    quote_untrusted,
    sanitize_untrusted,
)

MAX_GATHER_FILES = 40
MAX_FILE_BYTES = 100_000
MAX_TREE_BYTES = 5_000_000
# Files larger than this are skipped with a note instead of being opened.
MAX_SCAN_FILE_BYTES = 2_000_000
# GitHub gather limits: stop after this many failed raw fetches or this many seconds.
MAX_GITHUB_FAILED_FETCHES = 10
MAX_GITHUB_SECONDS = 60.0
GITHUB_HOSTS = {"github.com", "www.github.com", "raw.githubusercontent.com"}
GITHUB_FETCH_HOSTS = GITHUB_HOSTS | {"api.github.com"}
_GITHUB_SEGMENT_RE = re.compile(r"^[A-Za-z0-9_.-]+$")
SKIP_DIR_NAMES = {
    ".git",
    "vendor",
    "bower_components",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    ".cursor",
    "dist",
    "build",
    ".tox",
    ".mypy_cache",
    ".pytest_cache",
    ".wrangler",
}
TEXT_SUFFIXES = {
    ".js",
    ".mjs",
    ".cjs",
    ".ts",
    ".tsx",
    ".jsx",
    ".py",
    ".html",
    ".htm",
    ".xml",
    ".json",
    ".md",
    ".txt",
    ".css",
    ".java",
    ".cs",
    ".go",
    ".rb",
    ".php",
    ".vue",
    ".yml",
    ".yaml",
    ".toml",
    ".ini",
    ".cfg",
    ".conf",
    ".csproj",
    ".cshtml",
    ".razor",
    ".config",
    ".kt",
    ".kts",
    ".gradle",
    ".phtml",
    ".twig",
    ".tpl",
    ".liquid",
    ".sql",
    ".jsonc",
    ".mts",
    ".cts",
}
TEXT_FILE_NAMES = {"dockerfile", "makefile", "gemfile", "pipfile", "procfile"}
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


def _yes(value: Any) -> bool:
    return str(value or "").strip().lower() in YES_ANSWERS


class SupervisedToolHandler:
    def __init__(self, inventory: InventoryToolHandler | None = None) -> None:
        self.inventory = inventory or InventoryToolHandler()
        self.last_scan_target = ""

    def gather_anet_excerpts(
        self,
        source: str,
        hint: str = "",
        max_files: int = MAX_GATHER_FILES,
        workspace_roots: list[str] | None = None,
    ) -> str:
        from anet_vas_smb_mcp.utils.skill_gates import start_refusal

        refusal = start_refusal()
        if refusal:
            return refusal
        raw = (source or "").strip()
        if not raw:
            return (
                "# Gather refused\n\n"
                "Pass a local path or a public GitHub URL. "
                "This tool builds excerpts and then calls `inventory_anet_integration`. "
                "It does not send a payment and does not assume merchant values."
            )
        limit = max(1, min(int(max_files or MAX_GATHER_FILES), MAX_GATHER_FILES))
        if _looks_like_url(raw):
            self.last_scan_target = ""
            items, meta = _gather_github(raw, limit)
        else:
            bound = _bound_local_source(raw, workspace_roots)
            if isinstance(bound, str):
                return bound
            items, meta = _gather_local(bound, limit)
            if not isinstance(items, str):
                self.last_scan_target = str(bound if bound.is_dir() else bound.parent)
        if isinstance(items, str):
            return items
        refused = [item for item in items if item.get("refused")]
        usable = [item for item in items if not item.get("refused")]
        lines = [
            "# Gathered excerpts",
            "",
            UNTRUSTED_SCAN_BANNER,
            "",
            "- Guidance only. This MCP does not send a payment.",
            "- Prefer the existing excerpt inventory path. Merchant values stay unanswered until the code shows them or the user answers.",
            "- Secret files are refused. Demo values are not answers.",
            f"- Source: {quote_untrusted(meta.get('source'))}",
            f"- Mode: {quote_untrusted(meta.get('mode'))}",
            f"- Usable files: {len(usable)}",
            f"- Refused secret paths: {len(refused)}",
        ]
        if hint.strip():
            lines.append(f"- Client hint: {quote_untrusted(hint)}")
        if meta.get("authenticated"):
            lines.append(f"- authenticated: {sanitize_untrusted(meta['authenticated'])}")
        if meta.get("ref"):
            lines.append(f"- Branch: {quote_untrusted(meta['ref'])}")
        if meta.get("note"):
            lines.append(f"- Note: {sanitize_untrusted(meta['note'])}")
        if refused:
            lines.append("- Refused: " + ", ".join(quote_untrusted(item.get("path")) for item in refused[:20]))
        if not usable:
            lines.extend(
                [
                    "",
                    "## Open questions",
                    "",
                    "- No usable source excerpts were gathered. Pass source excerpts, or choose a path/URL that includes page, route, and payment fields.",
                ]
            )
            return maybe_append("\n".join(lines), "gather", _gather_fields(usable, refused))
        files_json = json.dumps(
            [{"path": item["path"], "excerpt": item["excerpt"]} for item in usable],
            ensure_ascii=True,
        )
        inventory = self.inventory.inventory_anet_integration(files=files_json, hint=hint)
        lines.extend(["", "## Inventory from gathered excerpts", "", inventory])
        return maybe_append("\n".join(lines), "gather", _gather_fields(usable, refused))

    def collect_excerpts(
        self,
        source: str,
        max_files: int = MAX_GATHER_FILES,
        workspace_roots: list[str] | None = None,
    ) -> tuple[str, dict[str, Any]]:
        """Return (files JSON, meta) for a local path or GitHub URL, or (error text, meta)."""
        raw = (source or "").strip()
        limit = max(1, min(int(max_files or MAX_GATHER_FILES), MAX_GATHER_FILES))
        if _looks_like_url(raw):
            self.last_scan_target = ""
            items, meta = _gather_github(raw, limit)
        else:
            bound = _bound_local_source(raw, workspace_roots)
            if isinstance(bound, str):
                meta = {"source": sanitize_untrusted(raw), "mode": "local", "error": True}
                return bound, meta
            items, meta = _gather_local(bound, limit)
            if not isinstance(items, str):
                self.last_scan_target = str(bound if bound.is_dir() else bound.parent)
        if isinstance(items, str):
            meta["error"] = True
            return items, meta
        usable = [item for item in items if not item.get("refused")]
        meta["refused"] = [item.get("path") for item in items if item.get("refused")]
        if not usable:
            meta["error"] = True
            return "No usable source excerpts were gathered from that path or URL.", meta
        files_json = json.dumps(
            [{"path": item["path"], "excerpt": item["excerpt"]} for item in usable],
            ensure_ascii=True,
        )
        return files_json, meta

    def propose_file_writes(
        self,
        proposals: str,
        answers: str = "",
        files: str = "",
        mode: str = "dry_run",
        root: str = "",
    ) -> str:
        mode_key = (mode or "dry_run").strip().lower() or "dry_run"
        if mode_key in {"dry-run", "dryrun", "propose"}:
            mode_key = "dry_run"
        if mode_key in {"write", "opt_in", "opt-in", "apply"}:
            return (
                "# Propose writes refused\n\n"
                "`propose_file_writes` is read-only. Call `apply_file_writes` only after the developer opts in. "
                "This tool never auto-writes the merchant tree."
            )
        if mode_key != "dry_run":
            return (
                "# Propose writes refused\n\n"
                "Mode must be `dry_run`. "
                "This tool never auto-writes the merchant tree."
            )
        parsed = _parse_proposals(proposals)
        if isinstance(parsed, str):
            return parsed
        answer_map = _parse_answers(answers)
        if isinstance(answer_map, str):
            return answer_map

        facts: dict[str, Any] = {"code_product": "unidentified", "companions": []}
        product = "unidentified"
        from anet_vas_smb_mcp.utils.questionnaire import (
            claim_conflict,
            claim_conflict_reply,
            questionnaire_complete,
            walk_product,
        )
        from anet_vas_smb_mcp.utils.ready_answers import normalize_origin

        origin = str(answer_map.get("origin") or answer_map.get("targetOrigins") or "")
        if origin:
            origin_status, _stored = normalize_origin(origin)
            if origin_status == "invalid":
                return (
                    "# Propose writes refused\n\n"
                    "The origin is not a usable https page origin. "
                    "A package-registry host is not a Unified Checkout origin."
                )
        raw_form = str(answer_map.get("jwt_form") or "").strip()
        if is_http_signature(raw_form):
            return http_signature_refusal()
        if raw_form and not normalize_jwt_form(raw_form):
            return jwt_form_unanswered_reply()
        if not files.strip() and not questionnaire_complete(answer_map):
            return (
                "# Propose writes refused\n\n"
                "Propose does not open from answers alone. Pass inventory excerpts, "
                "or complete the questionnaire so the claimed integration is named. "
                "Answers stay user claims, not code signals."
            )
        if files.strip():
            file_items = _parse_files(files)
            if isinstance(file_items, str):
                return file_items
            usable = [item for item in file_items if not item.get("refused")]
            if usable:
                facts = _collect_facts(usable)
                product, _evidence, _missing = _detect_product(facts, "")
                facts["companions"] = _detect_companions(facts, "")
                facts["code_product"] = product
                claimed_conflict = claim_conflict(product, answer_map)
                if claimed_conflict:
                    return claim_conflict_reply(product, claimed_conflict)
        else:
            answer_map = dict(answer_map)
            answer_map.setdefault("wants_assessment", "yes")
        product = walk_product(str(facts.get("code_product") or product), answer_map)
        questions = _open_questions(product, facts, answer_map)
        required_open = [item for item in questions if item.get("required")]
        if required_open:
            lines = [
                "# Propose writes refused",
                "",
                "Required answers are still open. Do not write or propose a filled merchant tree yet.",
                "Ask and wait. A sample, a usual option, and silence are not answers.",
                "",
                "## Open required questions",
                "",
            ]
            for item in required_open:
                lines.append(f"- `{item['id']}`: {item['question']}")
            return "\n".join(lines)

        refused: list[str] = []
        accepted: list[dict[str, str]] = []
        for item in parsed:
            path = item["path"]
            content = item["content"]
            reason = _proposal_refusal(path, content, answer_map, facts)
            if reason:
                refused.append(f"`{path}`: {reason}")
                continue
            accepted.append({"path": path, "content": content})

        lines = [
            "# Propose file writes",
            "",
            f"- Mode: `{mode_key}`",
            "- Default is dry-run. This tool never auto-writes the merchant tree.",
            "- Secret paths stay refused. CIM/ARB migration files are not invented.",
            "- Merchant values stay placeholders unless the inventory or the answers supplied them.",
            "- This MCP does not send a payment.",
            f"- Accepted proposals: {len(accepted)}",
            f"- Refused proposals: {len(refused)}",
            "",
        ]
        if refused:
            lines.extend(["## Refused", ""])
            for row in refused:
                lines.append(f"- {row}")
            lines.append("")
        if not accepted:
            lines.append("No accepted proposals.")
            return "\n".join(lines)

        root_text = (root or "").strip()
        root_path: Path | None = None
        if root_text:
            candidate = Path(root_text).expanduser().resolve()
            if candidate.is_dir():
                root_path = candidate

        lines.extend(["## Dry-run proposals", ""])
        existing: dict[str, Path] = {}
        for item in accepted:
            lines.append(f"### `{item['path']}`")
            lines.append("")
            target = _target_in_root(root_path, item["path"]) if root_path else None
            if target is not None and target.is_file():
                existing[item["path"]] = target
                lines.append("Existing file. Unified diff against the current content:")
                lines.append("")
                lines.append("```diff")
                lines.append(_unified_diff(target, item["path"], item["content"]))
                lines.append("```")
            else:
                lines.append("```")
                lines.append(item["content"])
                lines.append("```")
            lines.append("")

        lines.append(
            "Nothing was written. Call `apply_file_writes` with `answers.write_confirm=yes` and `root` only when the developer opts in."
        )
        if existing:
            lines.append(
                "Existing files are only replaced when `answers.overwrite=yes` is also set: "
                + ", ".join(f"`{path}`" for path in existing)
                + "."
            )
        return "\n".join(lines)

    def apply_file_writes(
        self,
        proposals: str,
        answers: str = "",
        files: str = "",
        root: str = "",
        workspace_roots: list[str] | None = None,
        confirmed: bool = False,
    ) -> str:
        """Write accepted proposals after opt-in. Never auto-writes the merchant tree."""
        preview = self.propose_file_writes(proposals=proposals, answers=answers, files=files, root=root)
        if preview.startswith("# Propose writes refused") or preview.startswith("Pass `proposals`") or preview.startswith(
            "Could not parse"
        ):
            return preview.replace("# Propose writes refused", "# Apply writes refused", 1)
        answer_map = _parse_answers(answers)
        if isinstance(answer_map, str):
            return answer_map
        parsed = _parse_proposals(proposals)
        if isinstance(parsed, str):
            return parsed
        facts: dict[str, Any] = {"code_product": "unidentified", "companions": []}
        if files.strip():
            file_items = _parse_files(files)
            if isinstance(file_items, str):
                return file_items
            usable = [item for item in file_items if not item.get("refused")]
            if usable:
                facts = _collect_facts(usable)
        accepted: list[dict[str, str]] = []
        refused: list[str] = []
        for item in parsed:
            reason = _proposal_refusal(item["path"], item["content"], answer_map, facts)
            if reason:
                refused.append(f"{quote_untrusted(item['path'])}: {reason}")
                continue
            accepted.append(item)
        lines = [
            "# Apply file writes",
            "",
            "- Opt-in only. This tool never auto-writes the merchant tree.",
            "- Secret paths stay refused. CIM/ARB migration files are not invented.",
            "- This MCP does not send a payment.",
            f"- Accepted proposals: {len(accepted)}",
            f"- Refused proposals: {len(refused)}",
            "",
        ]
        if refused:
            lines.extend(["## Refused", ""])
            lines.extend(f"- {row}" for row in refused)
            lines.append("")
        if not accepted:
            lines.append("No accepted proposals. Nothing was written.")
            return "\n".join(lines)
        if not confirmed and not _yes(answer_map.get("write_confirm")):
            lines.extend(
                [
                    "## Apply blocked",
                    "",
                    "- Opt-in required. Confirm the listed files and root, and set `answers.write_confirm` to `yes`.",
                    "- Silence is not opt-in. Nothing was written.",
                ]
            )
            return "\n".join(lines)
        root_text = (root or "").strip()
        if not root_text:
            lines.extend(["## Apply blocked", "", "- `root` is required for apply. Nothing was written."])
            return "\n".join(lines)
        root_path = Path(root_text).expanduser().resolve()
        if not root_path.is_dir():
            lines.extend(
                [
                    "## Apply blocked",
                    "",
                    f"- Root {quote_untrusted(root_path)} must be an existing directory. Nothing was written.",
                ]
            )
            return "\n".join(lines)
        allowed = [item for item in (workspace_roots or []) if str(item).strip()]
        if self.last_scan_target:
            allowed.append(self.last_scan_target)
        if workspace_roots is not None and not path_within_any_root(root_path, allowed):
            lines.extend(
                [
                    "## Apply blocked",
                    "",
                    "- `root` must stay inside the client's workspace roots or the resolved scan target.",
                    "- Nothing was written.",
                ]
            )
            return "\n".join(lines)
        overwrite_ok = _yes(answer_map.get("overwrite"))
        written: list[str] = []
        apply_refused: list[str] = []
        for item in accepted:
            target = _target_in_root(root_path, item["path"])
            if target is None:
                apply_refused.append(f"{quote_untrusted(item['path'])}: path escapes root.")
                continue
            unresolved = root_path / _normalize_write_path(item["path"])
            if _path_has_symlink(root_path, unresolved):
                apply_refused.append(f"{quote_untrusted(item['path'])}: symlink write targets are refused.")
                continue
            rel = target.relative_to(root_path).as_posix()
            if is_secret_path_name(str(target)):
                apply_refused.append(f"{quote_untrusted(item['path'])}: secret path refused.")
                continue
            path_reason = _write_path_reason(rel)
            if path_reason:
                apply_refused.append(f"{quote_untrusted(item['path'])}: {path_reason}.")
                continue
            if target.exists() and not target.is_file():
                apply_refused.append(f"{quote_untrusted(item['path'])}: target exists and is not a regular file.")
                continue
            if target.is_file() and not overwrite_ok:
                apply_refused.append(
                    f"{quote_untrusted(item['path'])}: file exists; set `answers.overwrite=yes` after reviewing the diff."
                )
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(item["content"], encoding="utf-8")
            written.append(str(target))
        lines.extend(["## Apply result", ""])
        if written:
            lines.append("- Wrote:")
            for path in written:
                lines.append(f"  - {quote_untrusted(path)}")
        else:
            lines.append("- Wrote nothing.")
        if apply_refused:
            lines.append("- Apply refused:")
            for row in apply_refused:
                lines.append(f"  - {row}")
        lines.append(
            "- Reminder: existing CIM profiles and ARB subscriptions still need the official PCI-compliant data transfer. This guide does not invent those steps."
        )
        return "\n".join(lines)

    def get_compile_test_commands(
        self,
        language: str = "",
        files: str = "",
        answers: str = "",
        product: str = "",
    ) -> str:
        lang, language_error = resolve_coding_language(language, files, answers)
        if language_error:
            return language_error
        if not lang:
            return language_unanswered_reply()

        answer_map = _parse_answers(answers)
        if isinstance(answer_map, str):
            return answer_map
        product_label = (product or str(answer_map.get("product") or "")).strip() or "replacement"
        env_label = str(answer_map.get("environment") or "").strip().lower()
        raw_form = str(answer_map.get("jwt_form") or "").strip()
        if is_http_signature(raw_form):
            return http_signature_refusal()
        form_key = normalize_jwt_form(raw_form)
        if raw_form and not form_key:
            return jwt_form_unanswered_reply()
        host = ApiHosts.VAS_CAS if env_label in {"", "sandbox", "cas", "test"} else ApiHosts.VAS_PRODUCTION
        if env_label not in {"", "sandbox", "cas", "test", "production", "live"}:
            host = "(ask which environment first)"

        lines = [
            "# Compile and test commands",
            "",
            "- Commands and expected outcomes only. This MCP does not run merchant compile or test.",
            "- Do not run against live keys from this MCP. This MCP does not send a payment.",
            "- No crypto or signing recipes are included here.",
            f"- Language: `{lang}`",
            f"- Product context: `{product_label}`",
            f"- VAS host for human Sandbox/Production checks: `{host}`",
            (
                f"- JWT form: `{form_key}`"
                if form_key
                else "- JWT form: unanswered. Ask before treating auth compile/test as settled."
            ),
            "",
            "## Host commands",
            "",
        ]
        lines.extend(_language_commands(lang))
        if form_key == "rest_sdk":
            lines.extend(
                [
                    "",
                    official_sdk_resources(lang),
                    "",
                    "- After installing the official REST Client SDK in the merchant tree, run that language's "
                    "usual compile/unit tests. This MCP does not download the SDK or POST a payment.",
                ]
            )
        lines.extend(
            [
                "",
                "## Expected outcomes",
                "",
                "- Compile/unit tests exit 0 with no secret values printed.",
                "- Unified Checkout: session created; checkout mounts; approval and decline stay separate.",
                "- Payment decline status is `DECLINED` on the official response-code page.",
                "- Keep session failure, shopper cancel, `DECLINED`, `INVALID_REQUEST`, and held-for-review labels separate.",
                f"- Sandbox results are visible at `{PortalUrls.SANDBOX}`. Production portal is `{PortalUrls.PRODUCTION}`.",
                "- Call `get_response_code_guide` for outcome wording. Call `check_replacement` on excerpts after the host writes files.",
                "",
                "## Out of scope for this MCP",
                "",
                "- Running these commands",
                "- Downloading or vendoring official SDK binaries",
                "- POSTing a payment",
                "- Filling merchant secrets or demo cards into the replacement",
            ]
        )
        return "\n".join(lines)


def _gather_fields(usable: list[dict[str, Any]], refused: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "usable_files": len(usable),
        "secret_refusals": sorted(str(item.get("path")) for item in refused),
    }


def _looks_like_url(value: str) -> bool:
    parsed = urlparse(value)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def _bound_local_source(raw: str, workspace_roots: list[str] | None) -> Path | str:
    """Resolve a local gather source and refuse it when it leaves the workspace roots."""
    try:
        resolved = Path(raw).expanduser().resolve()
    except (OSError, RuntimeError):
        return f"# Gather refused\n\nLocal path {quote_untrusted(raw)} could not be resolved."
    if workspace_roots is not None and not path_within_any_root(resolved, workspace_roots):
        return (
            "# Gather refused\n\n"
            f"Local path {quote_untrusted(resolved)} is outside the client's workspace roots."
        )
    return Path(raw).expanduser()


def _gather_local(root: Path, limit: int) -> tuple[list[dict[str, Any]] | str, dict[str, Any]]:
    try:
        expanded = root.expanduser()
        resolved = expanded.resolve()
    except (OSError, RuntimeError):
        return (
            f"# Gather refused\n\nLocal path {quote_untrusted(root)} could not be resolved.",
            {"source": mask_text(str(root)), "mode": "local"},
        )
    if not resolved.exists():
        safe = mask_text(str(resolved))
        return (
            f"# Gather refused\n\nLocal path {quote_untrusted(safe)} was not found.",
            {"source": safe, "mode": "local"},
        )
    if resolved.is_file():
        parent = root.expanduser().parent.resolve()
        if not _within_root(resolved, parent) and resolved != parent:
            return (
                "# Gather refused\n\n"
                f"Local file {quote_untrusted(root)} resolves outside its folder.",
                {"source": str(resolved), "mode": "local_file"},
            )
        file_notes: list[str] = []
        item = _read_local_file(resolved, resolved.parent, file_notes)
        if item is None:
            return (
                f"# Gather refused\n\nLocal file {quote_untrusted(resolved)} is not a usable text excerpt."
                + (f" {' '.join(file_notes)}" if file_notes else ""),
                {"source": str(resolved), "mode": "local_file"},
            )
        return [item], {"source": str(resolved), "mode": "local_file"}
    if not resolved.is_dir():
        return (
            f"# Gather refused\n\nLocal path {quote_untrusted(resolved)} is not a file or directory.",
            {"source": str(resolved), "mode": "local"},
        )
    # Resolve for the bounds check. Walk the caller path so Windows 8.3 names
    # stay the same as the path that was passed in.
    walk_root = expanded
    real_root = resolved
    items: list[dict[str, Any]] = []
    notes: list[str] = []
    usable = 0
    escaped = 0
    stopped = False
    # os.walk with in-place pruning: vendored/build trees are never walked, and directory
    # symlinks are never followed (followlinks=False).
    for dirpath, dirnames, filenames in os.walk(walk_root, followlinks=False):
        dirnames[:] = sorted(
            name
            for name in dirnames
            if name not in SKIP_DIR_NAMES and not os.path.islink(os.path.join(dirpath, name))
        )
        for filename in sorted(filenames):
            if usable >= limit:
                stopped = True
                break
            path = Path(dirpath) / filename
            if not _within_root(path, real_root):
                escaped += 1
                continue
            item = _read_local_file(path, walk_root, notes)
            if item is None:
                continue
            items.append(item)
            if not item.get("refused"):
                usable += 1
        if stopped:
            break
    if escaped:
        notes.append(f"Skipped {escaped} link(s) that resolve outside the folder.")
    if stopped or usable >= limit:
        notes.append(f"Stopped after {limit} usable files.")
    return items, {"source": str(walk_root), "mode": "local_dir", "note": " ".join(notes)}


def _within_root(path: Path, real_root: Path) -> bool:
    """True when ``path`` (following any links) stays inside ``real_root``."""
    try:
        resolved = path.resolve()
    except (OSError, RuntimeError):
        return False
    try:
        resolved.relative_to(real_root)
    except ValueError:
        return False
    return True


def _read_local_file(path: Path, root: Path, notes: list[str] | None = None) -> dict[str, Any] | None:
    try:
        rel = path.relative_to(root).as_posix()
    except ValueError:
        rel = path.name
    if is_secret_path_name(str(path)) or is_secret_path_name(rel):
        return {"path": rel, "refused": True}
    if path.suffix.lower() not in TEXT_SUFFIXES and path.name.lower() not in TEXT_FILE_NAMES:
        return None
    try:
        if not path.is_file():
            return None
        size = path.stat().st_size
        if size > MAX_SCAN_FILE_BYTES:
            if notes is not None:
                notes.append(f"Skipped large file `{rel}` ({size} bytes).")
            return None
        # Read at most the excerpt cap; never the whole file.
        with path.open("rb") as handle:
            data = handle.read(MAX_FILE_BYTES)
    except OSError:
        return None
    if b"\0" in data[:4096]:
        return None
    text = data.decode("utf-8", errors="replace")
    if len(text) > EXCERPT_LIMIT:
        text = text[:EXCERPT_LIMIT]
    # Config such as appsettings*.json is read, but secret-named values are masked.
    text, _changed = mask_named_values(text)
    return {"path": rel, "excerpt": text}


class _AllowlistRedirectHandler(HTTPRedirectHandler):
    """Follow a redirect only to an https GitHub host, and never forward Authorization."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D401, ANN001
        target = urlparse(newurl)
        if target.scheme != "https" or (target.hostname or "").lower() not in GITHUB_FETCH_HOSTS:
            raise HTTPError(newurl, code, "redirect to a host outside the GitHub allowlist refused", headers, fp)
        redirected = super().redirect_request(req, fp, code, msg, headers, newurl)
        if redirected is not None:
            redirected.remove_header("Authorization")
            redirected.headers.pop("Authorization", None)
            redirected.unredirected_hdrs.pop("Authorization", None)
        return redirected


_OPENER = build_opener(_AllowlistRedirectHandler)


def _gather_github(url: str, limit: int) -> tuple[list[dict[str, Any]] | str, dict[str, Any]]:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if host not in GITHUB_HOSTS or parsed.port not in {None, 443} or parsed.username or parsed.password:
        return (
            "# Gather refused\n\n"
            "Only local paths and `github.com` / `raw.githubusercontent.com` URLs are accepted. "
            "Without `ANET_VAS_SMB_GITHUB_TOKEN`, only public repositories are read. "
            "This tool does not clone with ambient `GITHUB_TOKEN` or `GH_TOKEN`.",
            {"source": url, "mode": "github"},
        )
    if parsed.scheme != "https":
        return (
            "# Gather refused\n\nOnly `https://` GitHub URLs are accepted.",
            {"source": url, "mode": "github"},
        )
    if host == "raw.githubusercontent.com":
        segments = [part for part in parsed.path.split("/") if part]
        if len(segments) < 4 or not all(_valid_github_segment(part) for part in segments[:2]) or any(
            part in {".", ".."} for part in segments
        ):
            return (
                "# Gather refused\n\nCould not parse a GitHub owner/repo from the URL.",
                {"source": url, "mode": "github_raw"},
            )
        name = Path(parsed.path).name or "remote.txt"
        if is_secret_path_name(name):
            return (
                "# Gather refused\n\nSecret paths stay refused.",
                {"source": url, "mode": "github_raw"},
            )
        text, err = _http_get_text(url)
        if err:
            return (_github_access_message(url, err), {"source": url, "mode": "github_raw"})
        text, _changed = mask_named_values(text[:EXCERPT_LIMIT])
        return (
            [{"path": name, "excerpt": text}],
            {"source": url, "mode": "github_raw", "authenticated": _auth_label()},
        )

    owner, repo, ref, subpath = _parse_github_url(parsed.path)
    if not owner or not repo:
        return (
            "# Gather refused\n\nCould not parse a GitHub owner/repo from the URL.",
            {"source": url, "mode": "github"},
        )
    ref, body, err = _github_tree(owner, repo, ref)
    if err:
        return (_github_access_message(url, err), {"source": url, "mode": "github_tree", "authenticated": _auth_label()})
    try:
        payload = json.loads(body)
    except json.JSONDecodeError:
        return (
            "# Gather refused\n\nGitHub tree response was not JSON.",
            {"source": url, "mode": "github_tree"},
        )
    if not isinstance(payload, dict):
        return (
            "# Gather refused\n\nGitHub tree response was not a tree object.",
            {"source": url, "mode": "github_tree"},
        )
    tree = payload.get("tree") or []
    items: list[dict[str, Any]] = []
    prefix = subpath.strip("/")
    notes = [
        "GitHub fetch with the opt-in ANET_VAS_SMB_GITHUB_TOKEN (authenticated: yes)."
        if _github_token()
        else "Public GitHub fetch only. No opt-in token was used (authenticated: no)."
    ]
    if payload.get("truncated"):
        notes.append(
            "GitHub truncated the tree listing for this repository, so some files were not seen. "
            "Pass a sub-folder URL or excerpts for the payment code."
        )
    failed = 0
    started = time.monotonic()
    usable = 0
    for node in tree:
        if usable >= limit:
            break
        if not isinstance(node, dict) or node.get("type") != "blob":
            continue
        path = str(node.get("path") or "")
        parts = path.split("/")
        if not path or any(part in {"", ".", ".."} for part in parts):
            continue
        if prefix and path != prefix and not path.startswith(prefix + "/"):
            continue
        if any(part in SKIP_DIR_NAMES for part in parts):
            continue
        if is_secret_path_name(path):
            items.append({"path": path, "refused": True})
            continue
        suffix = Path(path).suffix.lower()
        if suffix not in TEXT_SUFFIXES and Path(path).name.lower() not in TEXT_FILE_NAMES:
            continue
        size = node.get("size")
        if isinstance(size, int) and size > MAX_SCAN_FILE_BYTES:
            notes.append(f"Skipped large file `{path}` ({size} bytes).")
            continue
        if failed >= MAX_GITHUB_FAILED_FETCHES:
            notes.append(f"Stopped after {failed} failed raw fetches.")
            break
        if time.monotonic() - started > MAX_GITHUB_SECONDS:
            notes.append(f"Stopped after {int(MAX_GITHUB_SECONDS)} seconds of fetching.")
            break
        raw_url = (
            "https://raw.githubusercontent.com/"
            f"{quote(owner, safe='')}/{quote(repo, safe='')}/"
            f"{quote(ref, safe='/')}/{quote(path, safe='/')}"
        )
        text, file_err = _http_get_text(raw_url)
        if file_err:
            failed += 1
            continue
        text, _changed = mask_named_values(text[:EXCERPT_LIMIT])
        items.append({"path": path, "excerpt": text})
        usable += 1
    if usable >= limit:
        notes.append(f"Stopped after {limit} usable files.")
    note = " ".join(notes)
    if not items:
        return (
            "# Gather refused\n\n"
            "No usable text files were found under that GitHub URL. "
            "If the repository is private, set `ANET_VAS_SMB_GITHUB_TOKEN` or pass excerpts from a host that already has safe access. "
            "This MCP does not use ambient `GITHUB_TOKEN` or `GH_TOKEN`.",
            {"source": url, "mode": "github_tree", "note": note, "authenticated": _auth_label()},
        )
    return items, {"source": url, "mode": "github_tree", "note": note, "authenticated": _auth_label(), "ref": ref}


def _valid_github_segment(value: str) -> bool:
    return bool(value) and value not in {".", ".."} and bool(_GITHUB_SEGMENT_RE.match(value))


def _parse_github_url(path: str) -> tuple[str, str, str, str]:
    parts = [part for part in path.strip("/").split("/") if part]
    if len(parts) < 2:
        return "", "", "", ""
    owner, repo = parts[0], parts[1].removesuffix(".git")
    if not _valid_github_segment(owner) or not _valid_github_segment(repo):
        return "", "", "", ""
    if any(part in {".", ".."} for part in parts):
        return "", "", "", ""
    ref = ""
    subpath = ""
    if len(parts) >= 4 and parts[2] in {"tree", "blob"}:
        ref = parts[3]
        subpath = "/".join(parts[4:])
    elif len(parts) >= 3 and parts[2] not in {"tree", "blob", "releases", "issues", "pull"}:
        ref = parts[2]
    if ref and (".." in ref or not re.match(r"^[A-Za-z0-9_.\-/]+$", ref)):
        return "", "", "", ""
    return owner, repo, ref, subpath


def _http_get_text(url: str, accept: str = "text/plain", max_bytes: int = MAX_FILE_BYTES) -> tuple[str, str]:
    parsed = urlparse(url)
    if parsed.scheme != "https" or (parsed.hostname or "").lower() not in GITHUB_FETCH_HOSTS:
        return "", "only https GitHub hosts are fetched"
    request = Request(
        url,
        headers={
            "Accept": accept,
            "User-Agent": "anet-vas-smb-mcp-gather",
            **_github_auth_header(url),
        },
        method="GET",
    )
    try:
        with _OPENER.open(request, timeout=20) as response:  # noqa: S310 — https GitHub hosts only
            data = response.read(max_bytes + 1)
    except HTTPError as exc:
        return "", _http_error_text(exc)
    except URLError as exc:
        return "", str(exc.reason or exc)
    except (TimeoutError, OSError) as exc:
        return "", "timeout" if isinstance(exc, TimeoutError) else "network error"
    if len(data) > max_bytes:
        if max_bytes > MAX_FILE_BYTES:
            return "", "response exceeded size cap"
        data = data[:max_bytes]
    if b"\0" in data[:4096]:
        return "", "binary"
    return data.decode("utf-8", errors="replace"), ""


# --------------------------------------------------------------------------- GitHub default branch and token
# The token is read from the dedicated opt-in variable only, sent only to
# api.github.com and raw.githubusercontent.com over https, stripped on redirects,
# and never printed: replies say "authenticated: yes/no".
GITHUB_TOKEN_HOSTS = {"api.github.com", "raw.githubusercontent.com"}


def _github_token() -> str:
    return (os.environ.get(EnvNames.GITHUB_TOKEN) or "").strip()


def _auth_label() -> str:
    return "yes" if _github_token() else "no"


def _github_auth_header(url: str) -> dict[str, str]:
    token = _github_token()
    parsed = urlparse(url)
    if not token or parsed.scheme != "https" or (parsed.hostname or "").lower() not in GITHUB_TOKEN_HOSTS:
        return {}
    return {"Authorization": f"Bearer {token}"}


def _http_error_text(exc: HTTPError) -> str:
    headers = exc.headers if exc.headers is not None else {}
    remaining = str(headers.get("X-RateLimit-Remaining") or "").strip()
    if exc.code in {403, 429} and remaining == "0":
        reset = str(headers.get("X-RateLimit-Reset") or "").strip()
        when = ""
        if reset.isdigit():
            when = datetime.fromtimestamp(int(reset), tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        return f"HTTP {exc.code} rate limit" + (f" (resets at {when})" if when else "")
    return f"HTTP {exc.code}"


def _github_default_branch(owner: str, repo: str) -> tuple[str, str]:
    """Return (default_branch, error) from ``GET /repos/{owner}/{repo}``; empty branch when unknown."""
    body, err = _http_get_text(f"https://api.github.com/repos/{owner}/{repo}", accept="application/vnd.github+json")
    if err:
        return "", err
    try:
        payload = json.loads(body)
    except json.JSONDecodeError:
        return "", ""
    branch = payload.get("default_branch") if isinstance(payload, dict) else ""
    return (str(branch), "") if isinstance(branch, str) and branch.strip() else ("", "")


def _github_tree(owner: str, repo: str, ref: str) -> tuple[str, str, str]:
    """Return (ref, tree JSON text, error). No ref in the URL: the repo's default branch, then main, then master."""
    if ref:
        candidates = [ref]
    else:
        branch, err = _github_default_branch(owner, repo)
        if "rate limit" in err:
            return "", "", err
        candidates = [branch] if branch else ["main", "master"]
    last_err = ""
    for candidate in candidates:
        api_url = (
            f"https://api.github.com/repos/{quote(owner, safe='')}/{quote(repo, safe='')}"
            f"/git/trees/{quote(candidate, safe='')}?recursive=1"
        )
        body, err = _http_get_text(api_url, accept="application/vnd.github+json", max_bytes=MAX_TREE_BYTES)
        if not err:
            return candidate, body, ""
        last_err = err
        if err != "HTTP 404":
            break
    return candidates[-1], "", last_err


def _github_access_message(url: str, err: str) -> str:
    authenticated = _auth_label()
    if "rate limit" in err:
        return (
            "# Gather refused\n\n"
            f"GitHub rate limit reached reading {quote_untrusted(mask_text(url))} ({err}). "
            "Wait for the reset, set `ANET_VAS_SMB_GITHUB_TOKEN` in the MCP server environment for a higher limit, "
            "or clone the repository locally and scan the folder. "
            f"authenticated: {authenticated}. This MCP does not send a payment."
        )
    if err in {"HTTP 404", "HTTP 403", "HTTP 401"}:
        hint = (
            "The token in the environment cannot read this repository; check its scopes. "
            if authenticated == "yes"
            else "If the repository is private, set `ANET_VAS_SMB_GITHUB_TOKEN` in the MCP server environment. "
        )
        return (
            "# Gather refused\n\n"
            f"Could not read {quote_untrusted(mask_text(url))} ({err}). The repository, branch, or path was not found, or it is private. "
            + hint
            + "Or clone the repository locally and pass the folder path to scan. "
            f"authenticated: {authenticated}. This MCP does not send a payment."
        )
    return (
        "# Gather refused\n\n"
        f"Could not read {quote_untrusted(mask_text(url))} ({err}). "
        "Pass public excerpts, or have the host supply text from a path it can already open safely. "
        "This MCP does not use ambient `GITHUB_TOKEN` or `GH_TOKEN` and does not send a payment. "
        f"authenticated: {authenticated}."
    )


def preview_write_status(preview: str) -> str:
    """Classify a propose_file_writes reply before elicitation."""
    text = preview or ""
    if text.startswith("Could not parse") or text.startswith("Pass `proposals`") or text.startswith("Pass `answers`"):
        return "parse_error"
    if text.startswith("# Propose writes refused") or "Accepted proposals: 0" in text:
        return "none_accepted"
    return "ready"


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


def _language_commands(language: str) -> list[str]:
    key = language.strip().lower()
    if key in {"python", "py"}:
        return [
            "- `python -m compileall .`",
            "- `python -m unittest discover -s tests -v`",
            "- Optional project smoke only when the merchant already has one; do not POST a payment.",
        ]
    if key in {"javascript", "js", "typescript", "ts", "node", "nodejs"}:
        return [
            "- `npm run build` when the project defines a build script",
            "- `npm test` when the project defines tests",
            "- Optional `npm run lint` when present",
            "- Do not start a live charge script against Production keys.",
        ]
    if key in {"java"}:
        return [
            "- `mvn -q test` or `./gradlew test`",
            "- Compile-only: `mvn -q -DskipTests compile` or `./gradlew classes`",
        ]
    if key in {"csharp", "c#", "dotnet"}:
        return [
            "- `dotnet build`",
            "- `dotnet test`",
        ]
    if key in {"go", "golang"}:
        return [
            "- `go test ./...`",
            "- `go build ./...`",
        ]
    if key in {"php"}:
        return [
            "- `composer install` only when the project already uses Composer",
            "- `./vendor/bin/phpunit` when PHPUnit is present",
            "- `php -l` on changed PHP files",
        ]
    if key in {"ruby"}:
        return [
            "- `bundle exec rake test` or `bundle exec rspec` when present",
            "- `ruby -c` on changed Ruby files",
        ]
    return [
        f"- Use the standard compile and unit-test entry points for `{mask_text(language)}`.",
        "- Prefer local unit tests before any Sandbox browser check.",
    ]


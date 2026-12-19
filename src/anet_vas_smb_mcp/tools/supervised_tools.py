"""Supervised migration surfaces: gather, propose writes, compile/test commands.

These tools stay human-gated. They do not send a payment, do not invent merchant
values, and do not invent CIM/ARB migration steps. Default write mode is dry-run.
"""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from anet_vas_smb_mcp.services.jwt_auth import (
    jwt_form_unanswered_reply,
    normalize_jwt_form,
    official_sdk_resources,
)
from anet_vas_smb_mcp.tools.inventory_tools import (
    EXCERPT_LIMIT,
    InventoryToolHandler,
    SECRET_PATH_NAMES,
    YES_ANSWERS,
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
from anet_vas_smb_mcp.utils.constants import ApiHosts
from anet_vas_smb_mcp.utils.structured import maybe_append

MAX_GATHER_FILES = 40
MAX_FILE_BYTES = 100_000
SKIP_DIR_NAMES = {
    ".git",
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

    def gather_anet_excerpts(self, source: str, hint: str = "", max_files: int = MAX_GATHER_FILES) -> str:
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
            items, meta = _gather_github(raw, limit)
        else:
            items, meta = _gather_local(Path(raw).expanduser(), limit)
        if isinstance(items, str):
            return items
        refused = [item for item in items if item.get("refused")]
        usable = [item for item in items if not item.get("refused")]
        lines = [
            "# Gathered excerpts",
            "",
            "- Guidance only. This MCP does not send a payment.",
            "- Prefer the existing excerpt inventory path. Merchant values stay unanswered until the code shows them or the user answers.",
            "- Secret files are refused. Demo values are not answers.",
            f"- Source: `{meta.get('source')}`",
            f"- Mode: `{meta.get('mode')}`",
            f"- Usable files: {len(usable)}",
            f"- Refused secret paths: {len(refused)}",
        ]
        if meta.get("authenticated"):
            lines.append(f"- authenticated: {meta['authenticated']}")
        if meta.get("ref"):
            lines.append(f"- Branch: `{meta['ref']}`")
        if meta.get("note"):
            lines.append(f"- Note: {meta['note']}")
        if refused:
            lines.append("- Refused: " + ", ".join(f"`{item.get('path')}`" for item in refused[:20]))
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

    def collect_excerpts(self, source: str, max_files: int = MAX_GATHER_FILES) -> tuple[str, dict[str, Any]]:
        """Return (files JSON, meta) for a local path or public GitHub URL, or (error text, meta)."""
        raw = (source or "").strip()
        limit = max(1, min(int(max_files or MAX_GATHER_FILES), MAX_GATHER_FILES))
        if _looks_like_url(raw):
            items, meta = _gather_github(raw, limit)
        else:
            items, meta = _gather_local(Path(raw).expanduser(), limit)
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
        if mode_key in {"write", "opt_in", "opt-in"}:
            mode_key = "apply"
        if mode_key not in {"dry_run", "apply"}:
            return (
                "# Propose writes refused\n\n"
                "Mode must be `dry_run` (default) or `apply`. "
                "This tool never auto-writes the merchant tree."
            )
        parsed = _parse_proposals(proposals)
        if isinstance(parsed, str):
            return parsed
        answer_map = _parse_answers(answers)
        if isinstance(answer_map, str):
            return answer_map

        facts: dict[str, Any] = {}
        product = "unidentified"
        if files.strip():
            file_items = _parse_files(files)
            if isinstance(file_items, str):
                return file_items
            usable = [item for item in file_items if not item.get("refused")]
            if usable:
                facts = _collect_facts(usable)
                product, _evidence, _missing = _detect_product(facts, "")
                facts["companions"] = _detect_companions(facts, "")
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

        lines.extend(["## Dry-run proposals", ""])
        for item in accepted:
            lines.append(f"### `{item['path']}`")
            lines.append("")
            lines.append("```")
            lines.append(item["content"])
            lines.append("```")
            lines.append("")

        if mode_key == "dry_run":
            lines.append("Nothing was written. Pass `mode=apply` with `answers.write_confirm=yes` and `root` only when the developer opts in.")
            return "\n".join(lines)

        if not _yes(answer_map.get("write_confirm")):
            lines.extend(
                [
                    "## Apply blocked",
                    "",
                    "- Opt-in required. Set `answers.write_confirm` to `yes` and pass `root`.",
                    "- Silence is not opt-in. Nothing was written.",
                ]
            )
            return "\n".join(lines)
        root_text = (root or "").strip()
        if not root_text:
            lines.extend(
                [
                    "## Apply blocked",
                    "",
                    "- `root` is required for apply. Nothing was written.",
                ]
            )
            return "\n".join(lines)

        root_path = Path(root_text).expanduser().resolve()
        if not root_path.exists() or not root_path.is_dir():
            lines.extend(
                [
                    "## Apply blocked",
                    "",
                    f"- Root `{root_path}` must be an existing directory. Nothing was written.",
                ]
            )
            return "\n".join(lines)

        written: list[str] = []
        apply_refused: list[str] = []
        for item in accepted:
            target = (root_path / item["path"]).resolve()
            try:
                target.relative_to(root_path)
            except ValueError:
                apply_refused.append(f"`{item['path']}`: path escapes root.")
                continue
            if is_secret_path_name(str(target)):
                apply_refused.append(f"`{item['path']}`: secret path refused.")
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(item["content"], encoding="utf-8")
            written.append(str(target))

        lines.extend(["## Apply result", ""])
        if written:
            lines.append("- Wrote:")
            for path in written:
                lines.append(f"  - `{path}`")
        else:
            lines.append("- Wrote nothing.")
        if apply_refused:
            lines.append("- Apply refused:")
            for row in apply_refused:
                lines.append(f"  - {row}")
        lines.append("- Reminder: existing CIM profiles and ARB subscriptions still need the official PCI-compliant data transfer. This guide does not invent those steps.")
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
                "- Sandbox results are visible at `https://cte.acceptance.visa.com/`. Production portal is `https://acceptance.visa.com/`.",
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


def _gather_local(root: Path, limit: int) -> tuple[list[dict[str, Any]] | str, dict[str, Any]]:
    if not root.exists():
        return (
            f"# Gather refused\n\nLocal path `{root}` was not found.",
            {"source": str(root), "mode": "local"},
        )
    if root.is_file():
        item = _read_local_file(root, root.parent)
        if item is None:
            return (
                f"# Gather refused\n\nLocal file `{root}` is not a usable text excerpt.",
                {"source": str(root), "mode": "local_file"},
            )
        return [item], {"source": str(root), "mode": "local_file"}
    if not root.is_dir():
        return (
            f"# Gather refused\n\nLocal path `{root}` is not a file or directory.",
            {"source": str(root), "mode": "local"},
        )
    items: list[dict[str, Any]] = []
    for path in sorted(root.rglob("*")):
        if len([row for row in items if not row.get("refused")]) >= limit:
            break
        if not path.is_file():
            continue
        if any(part in SKIP_DIR_NAMES for part in path.parts):
            continue
        item = _read_local_file(path, root)
        if item is None:
            continue
        items.append(item)
    note = ""
    if len([row for row in items if not row.get("refused")]) >= limit:
        note = f"Stopped after {limit} usable files."
    return items, {"source": str(root), "mode": "local_dir", "note": note}


def _read_local_file(path: Path, root: Path) -> dict[str, Any] | None:
    rel = path.relative_to(root).as_posix() if path.is_relative_to(root) else path.name
    if is_secret_path_name(str(path)) or is_secret_path_name(rel):
        return {"path": rel, "refused": True}
    if path.suffix.lower() not in TEXT_SUFFIXES and path.name.lower() not in TEXT_FILE_NAMES:
        return None
    try:
        data = path.read_bytes()
    except OSError:
        return None
    if b"\0" in data[:4096]:
        return None
    text = data[:MAX_FILE_BYTES].decode("utf-8", errors="replace")
    if len(text) > EXCERPT_LIMIT:
        text = text[:EXCERPT_LIMIT]
    return {"path": rel, "excerpt": text}


def _gather_github(url: str, limit: int) -> tuple[list[dict[str, Any]] | str, dict[str, Any]]:
    parsed = urlparse(url)
    host = (parsed.netloc or "").lower()
    if host not in {"github.com", "www.github.com", "raw.githubusercontent.com"}:
        return (
            "# Gather refused\n\n"
            "Only local paths and public `github.com` / `raw.githubusercontent.com` URLs are accepted. "
            "This tool does not clone private repos with stored credentials.",
            {"source": url, "mode": "github"},
        )
    if host == "raw.githubusercontent.com":
        text, err = _http_get_text(url)
        if err:
            return (_github_access_message(url, err), {"source": url, "mode": "github_raw"})
        name = Path(parsed.path).name or "remote.txt"
        if is_secret_path_name(name):
            return (
                "# Gather refused\n\nSecret paths stay refused.",
                {"source": url, "mode": "github_raw"},
            )
        return (
            [{"path": name, "excerpt": text[:EXCERPT_LIMIT]}],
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
    tree = payload.get("tree") or []
    items: list[dict[str, Any]] = []
    prefix = subpath.strip("/")
    for node in tree:
        if len([row for row in items if not row.get("refused")]) >= limit:
            break
        if node.get("type") != "blob":
            continue
        path = str(node.get("path") or "")
        if prefix and path != prefix and not path.startswith(prefix + "/"):
            continue
        if any(part in SKIP_DIR_NAMES for part in path.split("/")):
            continue
        if is_secret_path_name(path):
            items.append({"path": path, "refused": True})
            continue
        suffix = Path(path).suffix.lower()
        if suffix not in TEXT_SUFFIXES and Path(path).name.lower() not in TEXT_FILE_NAMES:
            continue
        raw_url = f"https://raw.githubusercontent.com/{owner}/{repo}/{ref}/{path}"
        text, file_err = _http_get_text(raw_url)
        if file_err:
            continue
        items.append({"path": path, "excerpt": text[:EXCERPT_LIMIT]})
    note = (
        "GitHub fetch with the GITHUB_TOKEN from the environment (authenticated: yes)."
        if _github_token()
        else "Public raw fetch only. No stored credentials were used (authenticated: no)."
    )
    if len([row for row in items if not row.get("refused")]) >= limit:
        note += f" Stopped after {limit} usable files."
    if not items:
        return (
            "# Gather refused\n\n"
            "No usable public text files were found under that GitHub URL. "
            "If the repository is private, pass excerpts from a host that already has safe access. "
            "This MCP does not clone with stored credentials.",
            {"source": url, "mode": "github_tree", "note": note, "authenticated": _auth_label()},
        )
    return items, {"source": url, "mode": "github_tree", "note": note, "authenticated": _auth_label(), "ref": ref}


def _parse_github_url(path: str) -> tuple[str, str, str, str]:
    parts = [part for part in path.strip("/").split("/") if part]
    if len(parts) < 2:
        return "", "", "", ""
    owner, repo = parts[0], parts[1].removesuffix(".git")
    ref = ""
    subpath = ""
    if len(parts) >= 4 and parts[2] in {"tree", "blob"}:
        ref = parts[3]
        subpath = "/".join(parts[4:])
    elif len(parts) >= 3 and parts[2] not in {"tree", "blob", "releases", "issues", "pull"}:
        ref = parts[2]
    return owner, repo, ref, subpath


def _http_get_text(url: str, accept: str = "text/plain") -> tuple[str, str]:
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
        with urlopen(request, timeout=20) as response:  # noqa: S310 — public GitHub/raw only
            data = response.read(MAX_FILE_BYTES + 1)
    except HTTPError as exc:
        return "", _http_error_text(exc)
    except URLError as exc:
        return "", str(exc.reason or exc)
    except TimeoutError:
        return "", "timeout"
    if len(data) > MAX_FILE_BYTES:
        data = data[:MAX_FILE_BYTES]
    if b"\0" in data[:4096]:
        return "", "binary"
    return data.decode("utf-8", errors="replace"), ""


# --------------------------------------------------------------------------- GitHub default branch and token
# The token is read from the environment only, sent only to api.github.com and
# raw.githubusercontent.com over https, and never printed: replies say "authenticated: yes/no".
GITHUB_TOKEN_HOSTS = {"api.github.com", "raw.githubusercontent.com"}


def _github_token() -> str:
    return (os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or "").strip()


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
        api_url = f"https://api.github.com/repos/{owner}/{repo}/git/trees/{candidate}?recursive=1"
        body, err = _http_get_text(api_url, accept="application/vnd.github+json")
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
            f"GitHub rate limit reached reading `{url}` ({err}). "
            "Wait for the reset, set `GITHUB_TOKEN` in the MCP server environment for a higher limit, "
            "or clone the repository locally and scan the folder. "
            f"authenticated: {authenticated}. This MCP does not send a payment."
        )
    if err in {"HTTP 404", "HTTP 403", "HTTP 401"}:
        hint = (
            "The token in the environment cannot read this repository; check its scopes. "
            if authenticated == "yes"
            else "If the repository is private, set `GITHUB_TOKEN` (or `GH_TOKEN`) in the MCP server environment. "
        )
        return (
            "# Gather refused\n\n"
            f"Could not read `{url}` ({err}). The repository, branch, or path was not found, or it is private. "
            + hint
            + "Or clone the repository locally and pass the folder path to scan. "
            f"authenticated: {authenticated}. This MCP does not send a payment."
        )
    return (
        "# Gather refused\n\n"
        f"Could not read `{url}` ({err}). "
        "Pass public excerpts, or have the host supply text from a path it can already open safely. "
        "This MCP does not clone private repos with stored credentials and does not send a payment. "
        f"authenticated: {authenticated}."
    )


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
    lowered_path = path.replace("\\", "/").lower()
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
    return ""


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
        f"- Use the standard compile and unit-test entry points for `{language}`.",
        "- Prefer local unit tests before any Sandbox browser check.",
    ]


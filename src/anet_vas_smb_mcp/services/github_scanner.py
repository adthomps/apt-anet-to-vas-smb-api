"""Public GitHub gather for Authorize.Net excerpts.

Fetches only https GitHub hosts. The opt-in token is never printed.
This scanner does not send a payment.
"""

from __future__ import annotations

import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

from anet_vas_smb_mcp.domain.gather_coverage import cover_folder_products
from anet_vas_smb_mcp.domain.parsing import EXCERPT_LIMIT
from anet_vas_smb_mcp.domain.scan_limits import (
    _GITHUB_SEGMENT_RE,
    GITHUB_FETCH_HOSTS,
    GITHUB_HOSTS,
    MAX_FILE_BYTES,
    MAX_GITHUB_FAILED_FETCHES,
    MAX_GITHUB_SECONDS,
    MAX_SCAN_FILE_BYTES,
    MAX_TREE_BYTES,
    SKIP_DIR_NAMES,
    TEXT_FILE_NAMES,
    TEXT_SUFFIXES,
    throttle_progress,
)
from anet_vas_smb_mcp.domain.scan_rank import candidate_score, select_ranked_paths
from anet_vas_smb_mcp.domain.secret_paths import is_secret_path_name
from anet_vas_smb_mcp.utils.constants import EnvNames
from anet_vas_smb_mcp.utils.redact import mask_named_values, mask_text
from anet_vas_smb_mcp.utils.untrusted import quote_untrusted

ProgressFn = Callable[[float, float | None, str], None]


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


def _gather_github(
    url: str, limit: int, on_progress: ProgressFn | None = None
) -> tuple[list[dict[str, Any]] | str, dict[str, Any]]:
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
    candidates: list[dict[str, Any]] = []
    progress = throttle_progress(on_progress)
    # Pass 1: score every eligible tree path. GitHub ranking uses path and manifest
    # signals because fetching every blob would burn the rate limit.
    for node in tree:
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
        candidates.append({"path": path, "score": candidate_score(path)})
        if progress is not None:
            progress(float(len(candidates)), None, path)
    selected = select_ranked_paths(candidates, limit)
    failed = 0
    started = time.monotonic()
    usable = 0
    # Pass 2: fetch the ranked files and manifests.
    for row in selected:
        path = str(row.get("path") or "")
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
        if progress is not None:
            progress(float(usable), float(limit), path)
    if len(candidates) > limit:

        def _read_github_candidate(row: dict[str, Any]) -> dict[str, Any] | None:
            nonlocal failed
            if failed >= MAX_GITHUB_FAILED_FETCHES:
                return None
            if time.monotonic() - started > MAX_GITHUB_SECONDS:
                return None
            path = str(row.get("path") or "")
            raw_url = (
                "https://raw.githubusercontent.com/"
                f"{quote(owner, safe='')}/{quote(repo, safe='')}/"
                f"{quote(ref, safe='/')}/{quote(path, safe='/')}"
            )
            text, file_err = _http_get_text(raw_url)
            if file_err:
                failed += 1
                return None
            text, _changed = mask_named_values(text[:EXCERPT_LIMIT])
            return {"path": path, "excerpt": text}

        items, covered = cover_folder_products(candidates, items, limit, _read_github_candidate)
        if covered:
            notes.append(
                "Read more files from gathered folders so mixed-tree suggested sources can name each product."
            )
    if len(candidates) > limit:
        notes.append(
            f"Ranked {len(candidates)} eligible files and kept the top {limit} payment-signal files plus manifests."
        )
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
    token = (os.environ.get(EnvNames.GITHUB_TOKEN) or "").strip()
    if not token:
        return ""
    from anet_vas_smb_mcp.utils.runtime_flags import read_only_http

    allow = (os.environ.get(EnvNames.HTTP_ALLOW_GITHUB_TOKEN) or "").strip().lower()
    if read_only_http and allow not in {"1", "true", "yes"}:
        return ""
    return token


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

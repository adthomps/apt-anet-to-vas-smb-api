"""Local-folder gather for Authorize.Net excerpts.

Reads only text files inside the requested root. Secret paths are refused.
This scanner does not send a payment.
"""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

from anet_vas_smb_mcp.domain.gather_coverage import cover_folder_products
from anet_vas_smb_mcp.domain.parsing import EXCERPT_LIMIT
from anet_vas_smb_mcp.domain.scan_limits import (
    MAX_FILE_BYTES,
    MAX_LOCAL_SECONDS,
    MAX_PASS1_FILES,
    MAX_REFUSED_LIST,
    MAX_SCAN_FILE_BYTES,
    SKIP_DIR_NAMES,
    TEXT_FILE_NAMES,
    TEXT_SUFFIXES,
    throttle_progress,
)
from anet_vas_smb_mcp.domain.scan_rank import candidate_score, select_ranked_paths
from anet_vas_smb_mcp.domain.secret_paths import is_secret_path_name
from anet_vas_smb_mcp.utils.redact import mask_named_values, mask_text
from anet_vas_smb_mcp.utils.target import path_within_any_root
from anet_vas_smb_mcp.utils.untrusted import quote_untrusted

ProgressFn = Callable[[float, float | None, str], None]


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


def _gather_local(
    root: Path, limit: int, on_progress: ProgressFn | None = None
) -> tuple[list[dict[str, Any]] | str, dict[str, Any]]:
    from anet_vas_smb_mcp.utils.runtime_flags import read_only_http

    if read_only_http:
        return (
            "# Gather refused\n\n"
            "This server is running in read-only streamable-http mode. "
            "Local filesystem scanning is disabled. Pass a public GitHub URL, or run the stdio server.",
            {"source": mask_text(str(root)), "mode": "local", "error": True},
        )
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
        if on_progress is not None:
            on_progress(1, 1, str(item.get("path") or resolved.name))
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
    notes: list[str] = []
    refused: list[dict[str, Any]] = []
    refused_extra = 0
    candidates: list[dict[str, Any]] = []
    escaped = 0
    walked = 0
    started = time.monotonic()
    progress = throttle_progress(on_progress)
    # Pass 1: walk every eligible path. Do not stop at the file cap.
    # os.walk with in-place pruning: vendored/build trees are never walked, and directory
    # symlinks are never followed (followlinks=False).
    capped = False
    for dirpath, dirnames, filenames in os.walk(walk_root, followlinks=False):
        if capped or walked >= MAX_PASS1_FILES or time.monotonic() - started > MAX_LOCAL_SECONDS:
            if not capped:
                notes.append(
                    f"Pass 1 stopped after {walked} files or {MAX_LOCAL_SECONDS:.0f} seconds."
                )
            break
        dirnames[:] = sorted(
            name
            for name in dirnames
            if name not in SKIP_DIR_NAMES and not os.path.islink(os.path.join(dirpath, name))
        )
        for filename in sorted(filenames):
            walked += 1
            if walked >= MAX_PASS1_FILES or time.monotonic() - started > MAX_LOCAL_SECONDS:
                notes.append(
                    f"Pass 1 stopped after {walked} files or {MAX_LOCAL_SECONDS:.0f} seconds."
                )
                capped = True
                break
            path = Path(dirpath) / filename
            if not _within_root(path, real_root):
                escaped += 1
                continue
            try:
                rel = path.relative_to(walk_root).as_posix()
            except ValueError:
                rel = path.name
            if is_secret_path_name(str(path)) or is_secret_path_name(rel):
                if len(refused) < MAX_REFUSED_LIST:
                    refused.append({"path": rel, "refused": True})
                else:
                    refused_extra += 1
                continue
            if path.suffix.lower() not in TEXT_SUFFIXES and path.name.lower() not in TEXT_FILE_NAMES:
                continue
            try:
                if not path.is_file():
                    continue
                size = path.stat().st_size
            except OSError:
                continue
            if size > MAX_SCAN_FILE_BYTES:
                notes.append(f"Skipped large file `{rel}` ({size} bytes).")
                continue
            peek = _peek_local_text(path)
            if peek is None:
                continue
            candidates.append({"path": rel, "abs": path, "score": candidate_score(rel, peek)})
            if progress is not None:
                progress(float(len(candidates)), None, rel)
    selected = select_ranked_paths(candidates, limit)
    items: list[dict[str, Any]] = list(refused)
    usable = 0
    # Pass 2: read full excerpts for the ranked files and manifests.
    for row in selected:
        item = _read_local_file(row["abs"], walk_root, notes)
        if item is None:
            continue
        items.append(item)
        if not item.get("refused"):
            usable += 1
        if progress is not None:
            progress(float(usable), float(limit), str(item.get("path") or row["path"]))
    if len(candidates) > limit:
        items, covered = cover_folder_products(
            candidates,
            items,
            limit,
            lambda row: _read_local_file(row["abs"], walk_root, notes),
        )
        if covered:
            notes.append(
                "Read more files from gathered folders so mixed-tree suggested sources can name each product."
            )
    if refused_extra:
        notes.append(f"{refused_extra} more secret paths were refused and omitted from the list.")
    if escaped:
        notes.append(f"Skipped {escaped} link(s) that resolve outside the folder.")
    if len(candidates) > limit:
        notes.append(
            f"Ranked {len(candidates)} eligible files and kept the top {limit} payment-signal files plus manifests."
        )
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


def _peek_local_text(path: Path) -> str | None:
    """Read a short prefix for ranking. Binary files return None."""
    try:
        with path.open("rb") as handle:
            data = handle.read(8192)
    except OSError:
        return None
    if b"\0" in data[:4096]:
        return None
    return data.decode("utf-8", errors="replace")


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


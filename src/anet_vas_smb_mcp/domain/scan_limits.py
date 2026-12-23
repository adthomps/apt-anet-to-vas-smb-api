"""Shared gather limits and text-file allowlists."""

from __future__ import annotations

import re
import time
from typing import Callable

ProgressFn = Callable[[float, float | None, str], None]

MAX_GATHER_FILES = 40
MAX_FILE_BYTES = 100_000
MAX_TREE_BYTES = 5_000_000
# Files larger than this are skipped with a note instead of being opened.
MAX_SCAN_FILE_BYTES = 2_000_000
# GitHub gather limits: stop after this many failed raw fetches or this many seconds.
MAX_GITHUB_FAILED_FETCHES = 10
MAX_GITHUB_SECONDS = 60.0
MAX_PASS1_FILES = 5_000
MAX_LOCAL_SECONDS = 20.0
MAX_REFUSED_LIST = 40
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
TEXT_FILE_NAMES = {"dockerfile", "makefile", "gemfile", "pipfile", "procfile", "go.mod"}


def throttle_progress(on_progress: ProgressFn | None) -> ProgressFn | None:
    """Emit progress at most every 50 items or 250 ms."""
    if on_progress is None:
        return None
    state = {"count": 0, "last": 0.0}

    def wrapped(progress: float, total: float | None, message: str) -> None:
        state["count"] += 1
        now = time.monotonic()
        done = total is not None and progress >= total
        if state["count"] == 1 or done or state["count"] % 50 == 0 or now - state["last"] >= 0.25:
            state["last"] = now
            on_progress(progress, total, message)

    return wrapped

"""Shared gather limits and text-file allowlists."""

from __future__ import annotations

import re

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
TEXT_FILE_NAMES = {"dockerfile", "makefile", "gemfile", "pipfile", "procfile", "go.mod"}
